from __future__ import annotations

import importlib
from pathlib import Path
from zipfile import ZipFile

import pytest
from app.document_common.ooxml import NS
from app.document_common.validation import validate_docx
from app.product_plan.docx.builder import generate_product_plan_docx
from app.product_plan.docx.content import validate_docx_body
from app.product_plan.input import parse_workbook
from app.product_plan.settings import get_product_plan_settings
from fastapi.testclient import TestClient
from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
KINDS = ["aio", "battery-box"]


def _modified(template: Path, tmp_path: Path, change) -> Path:
    book = load_workbook(template)
    change(book)
    path = tmp_path / f"{template.parent.parent.name}-edited.xlsx"
    book.save(path)
    return path


@pytest.mark.parametrize(
    ("kind", "expected_chapters", "expected_images", "expected_doc_num"),
    [
        ("aio", 13, 16, "201050164 MTR"),
        ("battery-box", 12, 2, "201050143 MTR"),
    ],
)
def test_standard_template_parses_and_builds_cleanly(
    kind: str, expected_chapters: int, expected_images: int, expected_doc_num: str, tmp_path: Path
):
    plan = get_product_plan_settings(kind)
    tpl = plan.template_dir / "input-template.xlsx"
    result = parse_workbook(tpl, tmp_path / "images", product_label=plan.spec.label)
    assert result.valid, result.issues
    assert result.issues == ()
    assert result.summary()["chapter_count"] == expected_chapters
    assert result.summary()["image_count"] == expected_images
    fields = {k: v["value"] for k, v in result.document.extra["fields"].items()}
    assert fields["document_number"] == expected_doc_num
    assert "\n" in fields["title_subject"]
    assert len(result.document.revision_history) >= 1

    # Verify repaired instrument quantities are text (no Excel date-serial corruption)
    inst_rows = result.document.extra["instruments"]["rows"]
    all_inst_text = " ".join(c["text"] for row in inst_rows for c in row)
    assert "46023" not in all_inst_text and "46024" not in all_inst_text
    assert "1/1" in all_inst_text and "3/3/1" in all_inst_text

    # Build DOCX and validate OOXML, bookmarks, VML margin labels, title block, and content parity
    out = tmp_path / f"{kind}.docx"
    report = generate_product_plan_docx(plan.master, out, fields, result.document)
    assert report["content_validation"]["valid"]
    assert report["content_validation"]["extra_paragraphs"] == 0
    assert report["content_validation"]["missing_paragraphs"] == 0
    ooxml = validate_docx(out, report["floating_drawings_expected"])
    assert ooxml["valid"], ooxml

    with ZipFile(out) as archive:
        doc = etree.fromstring(archive.read("word/document.xml"))
        bookmarks = set(doc.xpath("//w:bookmarkStart/@w:name", namespaces=NS))
        assert {"PlanSummary", "PlanBody"} <= bookmarks
        rels = etree.fromstring(archive.read("word/_rels/document.xml.rels"))
        first_rid = doc.xpath(
            "//w:sectPr/w:footerReference[@w:type='first']/@r:id",
            namespaces=NS,
        )[0]
        first_part = next(rel.get("Target") for rel in rels if rel.get("Id") == first_rid)
        footer = etree.fromstring(archive.read("word/" + first_part))
        footer_text = "".join(footer.xpath("//w:t/text()", namespaces=NS))
        assert "PlanTitleBlock" in footer.xpath("//w:bookmarkStart/@w:name", namespaces=NS)
        assert f"电子文件名：{expected_doc_num}" in footer_text
        for line in fields["title_subject"].splitlines():
            assert line.strip() in footer_text
        assert footer.xpath("//w:fldSimple[contains(@w:instr, 'NUMPAGES')]", namespaces=NS)

        # Body paragraphs and headings must stay left/both-aligned, never centered like the title
        title_p = doc.find("w:body/w:p", NS)
        assert title_p.xpath("string(w:pPr/w:jc/@w:val)", namespaces=NS) == "center"
        for p in doc.findall("w:body/w:p", NS)[1:]:
            if "".join(p.xpath(".//w:t/text()", namespaces=NS)).strip():
                assert p.xpath("string(w:pPr/w:jc/@w:val)", namespaces=NS) != "center"

        # Header contains portable VML copyright (no AlternateContent)
        hdr_rid = doc.xpath(
            "//w:sectPr/w:headerReference[@w:type='default']/@r:id",
            namespaces=NS,
        )[0]
        hdr_part = next(rel.get("Target") for rel in rels if rel.get("Id") == hdr_rid)
        header = etree.fromstring(archive.read("word/" + hdr_part))
        assert "版权所有：侵权必究" in "".join(header.xpath("//w:t/text()", namespaces=NS))
        assert not header.xpath("//*[local-name()='AlternateContent']")
        assert not footer.xpath("//*[local-name()='AlternateContent']")

    assert validate_docx_body(out, result.document, fields)["valid"]


@pytest.mark.parametrize("kind", KINDS)
def test_raw_unannotated_workbook_rejected_and_missing_required_document_number_detected(
    kind: str, tmp_path: Path
):
    plan = get_product_plan_settings(kind)
    tpl = plan.template_dir / "input-template.xlsx"

    # Missing template version binding -> UNSUPPORTED_TEMPLATE
    no_ver = _modified(tpl, tmp_path, lambda b: b.defined_names.__delitem__("sop_template_version"))
    res = parse_workbook(no_ver, tmp_path / "imgs1", product_label=plan.spec.label)
    assert not res.valid and res.issues[0].code == "UNSUPPORTED_TEMPLATE"

    # Clearing 电子文件名 in Excel still parses, leaving document_number blank for web supplement
    blank_num = _modified(tpl, tmp_path, lambda b: b["首页"].__setitem__("C52", None))
    res2 = parse_workbook(blank_num, tmp_path / "imgs2", product_label=plan.spec.label)
    assert res2.valid, res2.issues
    assert res2.document.extra["fields"]["document_number"]["value"] == ""


def test_aio_has_independent_polarity_chapter(tmp_path: Path):
    plan = get_product_plan_settings("aio")
    res = parse_workbook(plan.template_dir / "input-template.xlsx", tmp_path / "imgs")
    assert res.valid
    titles = [c.title for c in res.document.chapters]
    assert titles[0] == "调试中的注意事项"
    assert "互感器极性测试" in titles
    assert titles.index("互感器极性测试") == titles.index("绝缘电阻与耐压测试") + 1


def test_api_flow_supplement_isolation_delete_and_worker(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATABASE_URL", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("SOP_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("SOP_BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setenv("SOP_WORD_COM_ENABLED", "false")
    config = importlib.import_module("app.config")
    config.get_settings.cache_clear()
    main = importlib.import_module("app.main")
    assert main.engine.url.drivername == "sqlite"

    from app.product_plan.worker import claim_product_plan_task, run_product_plan_task

    with TestClient(main.app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "test-admin-password"},
        )
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}

        for kind in KINDS:
            base = f"/api/product-plans/{kind}"
            cfg = client.get(base + "/config").json()
            assert cfg["available"]
            assert cfg["template_status"] == "approved"
            assert cfg["input_template_available"]
            assert client.get(base + "/input-template").content[:2] == b"PK"

            p = client.post(base + "/projects", json={}, headers=headers).json()
            url = f"{base}/projects/{p['id']}"
            assert p["product_kind"] == kind and p["document_kind"] == "plan"

            # Upload workbook with missing 电子文件名 (C52) to test web supplement enforcement
            plan = get_product_plan_settings(kind)
            blank_xlsx = _modified(
                plan.template_dir / "input-template.xlsx",
                tmp_path,
                lambda b: b["首页"].__setitem__("C52", None),
            )
            up = client.post(
                url + "/source-file",
                files={"file": (f"{kind}.xlsx", blank_xlsx.read_bytes())},
                headers=headers,
            )
            assert up.status_code == 201 and up.json()["status"] == "parsed", up.text

            # Preflight blocked until required 电子文件名 is supplemented on web
            pf = client.get(url + "/preflight").json()
            assert not pf["ready"]
            assert any("电子文件名" in b["message"] for b in pf["blockers"])

            p = client.get(url).json()
            # Cannot override Excel-owned field
            assert (
                client.patch(
                    url,
                    json={"revision": p["revision"], "fields": {"document_title": "override"}},
                    headers=headers,
                ).status_code
                == 422
            )

            # Supplement required 电子文件名 + optional 拟制
            p = client.patch(
                url,
                json={
                    "revision": p["revision"],
                    "fields": {"document_number": "201059999 MTR", "drafter": "网页补填人"},
                },
                headers=headers,
            ).json()
            assert p["field_sources"]["document_number"]["kind"] == "supplement"
            assert p["field_sources"]["drafter"]["kind"] == "supplement"
            assert client.get(url + "/preflight").json()["ready"]

            # Enqueue generation and execute via worker consumer
            gen = client.post(
                url + "/generations",
                json={"idempotency_key": f"test-{kind}-{p['id']}", "allow_warnings": True},
                headers=headers,
            )
            assert gen.status_code == 202, gen.text
            task_id = claim_product_plan_task("test-worker")
            assert task_id == gen.json()["id"]
            run_product_plan_task(task_id)

            status_resp = client.get(f"{base}/generations/{task_id}").json()
            assert status_resp["status"] == "succeeded", status_resp
            docs = client.get(url + "/documents").json()
            assert len(docs) == 1
            dl = client.get(docs[0]["download_url"])
            assert dl.status_code == 200 and dl.content[:2] == b"PK"

            # Cross-kind isolation: AIO project not accessible under battery-box route
            other = "battery-box" if kind == "aio" else "aio"
            assert client.get(f"/api/product-plans/{other}/projects/{p['id']}").status_code == 404

            # Delete project cleanly
            assert client.delete(url, headers=headers).status_code == 204
            assert client.get(url).status_code == 404
