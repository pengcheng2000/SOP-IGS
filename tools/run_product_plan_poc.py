"""Native Word COM acceptance matrix for All in One and Battery Box test plans.

    python -X utf8 tools/run_product_plan_poc.py

Generates full, reduced/reordered, and home-overflow DOCX/PDF cases for each product,
verifying Word pagination (page 1 home+title block, page 2 summary, page 3 body),
0 orphan headings, exact 5.x/5.x.y/5.x.y.z heading numbers, and 0 extra/0 missing
paragraph parity both before and after Word COM finalization.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.document_common.ooxml import DocxGenerationError
from app.product_plan.docx.builder import generate_product_plan_docx
from app.product_plan.docx.content import validate_docx_body
from app.product_plan.docx.validator import (
    validate_pagination,
    validate_product_plan_docx,
)
from app.product_plan.input import parse_workbook
from app.product_plan.settings import get_product_plan_settings
from app.product_plan.worker import heading_mismatches


def run_case(kind: str, case_name: str, xlsx: Path, out_dir: Path, *, expect_overflow: bool = False, field_overrides: dict[str, str] | None = None) -> dict:
    plan = get_product_plan_settings(kind)
    case_dir = out_dir / kind / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    parsed = parse_workbook(xlsx, case_dir / "images", product_label=plan.spec.label)
    assert parsed.valid, f"{kind}/{case_name} parse failed: {parsed.issues}"
    fields = {k: v["value"] for k, v in parsed.document.extra["fields"].items()}
    if field_overrides:
        fields.update(field_overrides)
    docx_path = case_dir / f"{kind}-{case_name}.docx"
    pdf_path = case_dir / f"{kind}-{case_name}.pdf"
    gen = generate_product_plan_docx(plan.master, docx_path, fields, parsed.document)
    pre_val = validate_product_plan_docx(docx_path, gen["floating_drawings_expected"])
    assert pre_val["valid"], f"{kind}/{case_name} pre-word invalid: {pre_val}"

    with tempfile.TemporaryFile() as out_file, tempfile.TemporaryFile() as err_file:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "app.product_plan.docx.word",
                str(docx_path.resolve()),
                str(pdf_path.resolve()),
            ],
            cwd=str(ROOT / "backend"),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            stdout=out_file,
            stderr=err_file,
        )
        try:
            proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                check=False,
                capture_output=True,
            )
            raise
        out_file.seek(0)
        err_file.seek(0)
        stdout = out_file.read().decode("utf-8", errors="replace")
        stderr = err_file.read().decode("utf-8", errors="replace")
    assert proc.returncode == 0, f"{kind}/{case_name} Word COM failed: {stderr or stdout}"
    com = json.loads(stdout.strip().splitlines()[-1])
    time.sleep(1)
    overflow_detected = False
    try:
        validate_pagination(com)
    except DocxGenerationError as exc:
        if exc.code == "PAGE_LAYOUT_OVERFLOW":
            overflow_detected = True
        else:
            raise
    if expect_overflow:
        assert overflow_detected, f"{kind}/{case_name} expected overflow, got {com['bookmark_pages']}"
    else:
        assert not overflow_detected, f"{kind}/{case_name} unexpected overflow: {com['bookmark_pages']} title={com.get('title_block_page')}"
        mismatches = heading_mismatches(gen["expected_headings"], com)
        assert not mismatches, f"{kind}/{case_name} heading mismatches: {mismatches}"
        assert com.get("orphan_headings", 0) == 0, f"{kind}/{case_name} orphan headings: {com}"
    post_val = validate_product_plan_docx(docx_path, gen["floating_drawings_expected"])
    assert post_val["valid"], f"{kind}/{case_name} post-word invalid: {post_val}"
    post_content = validate_docx_body(docx_path, parsed.document, fields)
    assert post_content["valid"], f"{kind}/{case_name} content mismatch: {post_content}"
    return {
        "kind": kind,
        "case": case_name,
        "pages": com.get("pages"),
        "bookmark_pages": com.get("bookmark_pages"),
        "title_block_page": com.get("title_block_page"),
        "orphan_headings": com.get("orphan_headings", 0),
        "headings_moved": com.get("headings_moved_to_next_page", 0),
        "chapters": gen["chapter_count"],
        "tables": gen["table_count"],
        "images": gen["image_count"],
        "paragraphs": post_content["actual_paragraphs"],
        "overflow_detected": overflow_detected,
        "docx": str(docx_path),
        "pdf": str(pdf_path),
    }


def make_reduced_xlsx(src: Path, dst: Path) -> None:
    wb = load_workbook(src)
    # Keep 填写说明, 首页, first 3 test sheets (reversed), and 版本修改记录
    special = {"填写说明", "首页", "版本修改记录"}
    chapters = [name for name in wb.sheetnames if name not in special]
    keep = set(chapters[:3]) | special
    for name in list(wb.sheetnames):
        if name not in keep:
            del wb[name]
    # Reorder kept chapters to verify continuous renumbering
    kept_order = [wb.sheetnames[0], wb.sheetnames[1], *reversed(chapters[:3]), "版本修改记录"]
    wb._sheets = [wb[name] for name in kept_order]
    dst.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst)


def main() -> None:
    out_dir = ROOT / "tests" / "output" / "product-plan"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for kind in ("aio", "battery-box"):
        plan = get_product_plan_settings(kind)
        tpl = plan.template_dir / "input-template.xlsx"
        print(f"Running {kind} full...")
        results.append(
            run_case(
                kind,
                "full",
                tpl,
                out_dir,
                field_overrides={
                    "drafter": "测试拟制",
                    "reviewer_1": "审核甲",
                    "reviewer_2": "审核乙",
                    "reviewer_3": "/",
                    "standardizer": "标审丙",
                    "approver": "批准丁",
                },
            )
        )
        print(f"Running {kind} reduced...")
        reduced_xlsx = out_dir / kind / "reduced-input.xlsx"
        make_reduced_xlsx(tpl, reduced_xlsx)
        results.append(run_case(kind, "reduced", reduced_xlsx, out_dir))
        print(f"Running {kind} overflow...")
        results.append(
            run_case(
                kind,
                "overflow",
                tpl,
                out_dir,
                expect_overflow=True,
                field_overrides={"scope_text": "超长适用范围测试段落。" * 80},
            )
        )
    summary_path = out_dir / "word-acceptance.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
