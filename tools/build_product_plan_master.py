"""Derive production-safe master.docx + manifest.yaml for All in One and Battery Box test plans.

    python -X utf8 tools/build_product_plan_master.py

Combines the verified Word compatibility architecture of cabinet-test-plan
(paper-pinned VML outer frame, portable VML copyright/filename margin labels,
first-page footer title block with live page fields, unified typography & heading
indents) with the product-plan fields (independent 电子文件名, multiline E45
标题栏名称, and Excel-driven 版本修改记录).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from lxml import etree as E

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.document_common.blocks import _Builder, _paragraph_like
from app.document_common.model import Table, TableCell
from app.document_common.ooxml import (
    NS,
    DocxPackage,
    _drawing,
    paragraph_text,
    q,
)

FOOTER_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer"
FOOTER_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"

FIELDS = [
    {"key": "document_title", "label": "文档标题", "required": True},
    {"key": "scope_text", "label": "适用范围", "required": True, "multiline": True},
    {
        "key": "title_subject",
        "label": "标题栏名称",
        "required": True,
        "multiline": True,
        "placeholder": "例如：CPS ESS-项目简称（支持两行）",
    },
    {
        "key": "document_number",
        "label": "电子文件名",
        "required": True,
        "placeholder": "例如：201050164 MTR",
    },
    {"key": "document_code", "label": "编码", "required": True},
    {"key": "document_version", "label": "版本", "required": True},
    {"key": "archive_month", "label": "归档年月", "type": "month", "required": True},
    {"key": "product_line", "label": "所属产品", "placeholder": "例如：CPS ESS"},
    {"key": "drafter", "label": "拟制"},
    {"key": "reviewer_1", "label": "审核1"},
    {"key": "reviewer_2", "label": "审核2"},
    {"key": "reviewer_3", "label": "审核3"},
    {"key": "standardizer", "label": "标准化"},
    {"key": "approver", "label": "批准"},
]


def set_prop(parent, tag, **attrs):
    for node in parent.findall(f"w:{tag}", NS):
        parent.remove(node)
    node = E.Element(q("w", tag))
    following = parent.find("w:rPr", NS) if parent.tag == q("w", "pPr") else None
    if following is not None:
        following.addprevious(node)
    else:
        parent.append(node)
    for key, value in attrs.items():
        node.set(q("w", key), str(value))
    return node


def clean_paragraph(
    prototype,
    text,
    size=21,
    bold=False,
    heading=None,
    *,
    east_asia="宋体",
    after=0,
    line=300,
    jc: str | None = None,
):
    p = _paragraph_like(prototype, text)
    pr = p.find("w:pPr", NS)
    if pr is None:
        pr = E.Element(q("w", "pPr"))
        p.insert(0, pr)
    for tag in (
        "numPr",
        "sectPr",
        "pageBreakBefore",
        "pStyle",
        "keepNext",
        "keepLines",
        "tabs",
        "ind",
        "spacing",
        "outlineLvl",
        "jc",
    ):
        for n in pr.findall(f"w:{tag}", NS):
            pr.remove(n)
    set_prop(pr, "spacing", before=0, after=after, line=line, lineRule="auto")
    if jc:
        set_prop(pr, "jc", val=jc)
    if heading:
        set_prop(pr, "outlineLvl", val=heading - 1)
    for run in p.findall("w:r", NS):
        rp = run.find("w:rPr", NS)
        if rp is None:
            rp = E.Element(q("w", "rPr"))
            run.insert(0, rp)
        for tag in (
            "b",
            "bCs",
            "color",
            "sz",
            "szCs",
            "rFonts",
            "highlight",
            "vertAlign",
        ):
            for n in rp.findall(f"w:{tag}", NS):
                rp.remove(n)
        set_prop(
            rp,
            "rFonts",
            ascii="Times New Roman",
            eastAsia=east_asia,
            hAnsi="Times New Roman",
        )
        set_prop(rp, "sz", val=size)
        set_prop(rp, "szCs", val=size)
        if bold:
            set_prop(rp, "b")
            set_prop(rp, "bCs")
        elif heading is not None:
            set_prop(rp, "b", val=0)
            set_prop(rp, "bCs", val=0)
    return p


def sanitize_table(table, size=18):
    for row in table.findall("w:tr", NS):
        pr = row.find("w:trPr", NS)
        if pr is not None:
            for n in pr.findall("w:trHeight", NS):
                pr.remove(n)
        for cell in row.findall("w:tc", NS):
            tcpr = cell.find("w:tcPr", NS)
            if tcpr is not None:
                for tag in ("noWrap", "tcFitText", "shd"):
                    for n in tcpr.findall(f"w:{tag}", NS):
                        tcpr.remove(n)
            for p in list(cell.findall("w:p", NS)):
                replacement = clean_paragraph(
                    p, paragraph_text(p), size=size, line=240, jc="center"
                )
                p.addprevious(replacement)
                cell.remove(p)
    props = table.find("w:tblPr", NS)
    if props is not None:
        for tag in ("tblInd", "tblpPr"):
            for n in props.findall(f"w:{tag}", NS):
                props.remove(n)
        set_prop(props, "jc", val="center")
        borders = set_prop(props, "tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            set_prop(borders, edge, val="single", sz=4, color="000000")
    return table


def field(p, instruction):
    node = E.SubElement(p, q("w", "fldSimple"))
    node.set(q("w", "instr"), f" {instruction} ")
    r = E.SubElement(node, q("w", "r"))
    E.SubElement(r, q("w", "t")).text = "1"


def vml_margin_label(*, name: str, left: float, top: float, height: float, runs: list[tuple[str, str | None]]):
    """Build a self-contained portable VML vertical label with zero AlternateContent/WPS dependencies."""
    v = "urn:schemas-microsoft-com:vml"
    o = "urn:schemas-microsoft-com:office:office"
    pict = E.Element(q("w", "pict"), nsmap={"v": v, "o": o})
    shape = E.SubElement(pict, "{" + v + "}rect")
    shape.set("id", name)
    shape.set(
        "style",
        f"position:absolute;margin-left:{left}pt;margin-top:{top}pt;"
        f"width:56.55pt;height:{height}pt;rotation:180;v-text-anchor:middle;"
        "mso-position-horizontal-relative:page;mso-position-vertical-relative:page",
    )
    shape.set("filled", "f")
    shape.set("stroked", "f")
    shape.set("{" + o + "}allowincell", "f")
    textbox = E.SubElement(shape, "{" + v + "}textbox")
    textbox.set("style", "layout-flow:vertical")
    content = E.SubElement(textbox, q("w", "txbxContent"))
    paragraph = E.SubElement(content, q("w", "p"))
    props = E.SubElement(paragraph, q("w", "pPr"))
    set_prop(props, "spacing", before=0, after=0)
    for text, color in runs:
        run = E.SubElement(paragraph, q("w", "r"))
        rp = E.SubElement(run, q("w", "rPr"))
        set_prop(
            rp,
            "rFonts",
            ascii="Times New Roman",
            hAnsi="Times New Roman",
            eastAsia="宋体",
        )
        if color:
            set_prop(rp, "color", val=color)
        set_prop(rp, "sz", val=21)
        set_prop(rp, "szCs", val=21)
        t = E.SubElement(run, q("w", "t"))
        if text != text.strip():
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = text
    return pict


def ensure_second_footer(package: DocxPackage, first_rel):
    """Return a second footer relationship, creating word/footer2.xml if the source only has one."""
    existing = next(
        (
            rel
            for rel in package.relationships
            if rel.get("Type", "").endswith("/footer") and rel is not first_rel
        ),
        None,
    )
    if existing is not None:
        return existing
    used_names = set(package.entries)
    index = 2
    while f"word/footer{index}.xml" in used_names:
        index += 1
    target = f"footer{index}.xml"
    part_path = f"word/{target}"
    footer_root = E.Element(q("w", "ftr"), nsmap={"w": NS["w"], "r": NS["r"]})
    package.entries[part_path] = E.tostring(
        footer_root, xml_declaration=True, encoding="UTF-8", standalone=True
    )
    package._parts[part_path] = footer_root
    # Register relationship
    used_ids = {rel.get("Id") for rel in package.relationships}
    rid_num = 1
    while f"rId{rid_num}" in used_ids:
        rid_num += 1
    rel = E.SubElement(package.relationships, q("pr", "Relationship"))
    rel.set("Id", f"rId{rid_num}")
    rel.set("Type", FOOTER_REL_TYPE)
    rel.set("Target", target)
    # Register content type
    override = E.SubElement(package.content_types, q("ct", "Override"))
    override.set("PartName", f"/{part_path}")
    override.set("ContentType", FOOTER_CONTENT_TYPE)
    return rel


def build(source: Path, out: Path, *, template_key: str) -> None:
    package = DocxPackage(source)
    original = list(package.body)
    body_proto = next(
        copy.deepcopy(el)
        for el in original
        if el.tag == q("w", "p") and paragraph_text(el)
    )
    source_table = next(
        copy.deepcopy(el)
        for el in original
        if el.tag == q("w", "tbl") and len(el.findall("w:tr", NS)) >= 2
    )
    table_proto = sanitize_table(copy.deepcopy(source_table), 21)
    section = copy.deepcopy(original[-1])

    # Normalize margins to the production-verified first-page-footer layout
    margins = section.find("w:pgMar", NS)
    margins.set(q("w", "top"), "851")
    margins.set(q("w", "right"), "510")
    margins.set(q("w", "bottom"), "471")
    margins.set(q("w", "left"), "1418")
    margins.set(q("w", "header"), "0")
    margins.set(q("w", "footer"), "397")
    margins.set(q("w", "gutter"), "0")

    size = section.find("w:pgSz", NS)
    frame_left = int(margins.get(q("w", "left"))) / 20 - 4
    frame_top = int(margins.get(q("w", "top"))) / 20 - 1
    frame_right = int(margins.get(q("w", "right"))) / 20 - 4
    frame_bottom = 18
    for border in section.findall("w:pgBorders", NS):
        section.remove(border)

    # Strip old drawings/comments/customXml
    for node in package.document.xpath(
        "//w:drawing|//w:pict|//w:commentRangeStart|//w:commentRangeEnd|//w:commentReference",
        namespaces=NS,
    ):
        node.getparent().remove(node)
    for name in list(package.entries):
        if "comment" in name.lower() or name.startswith("customXml/"):
            del package.entries[name]
    for rel in list(package.relationships):
        if any(x in rel.get("Type", "").lower() for x in ("comment", "customxml")):
            package.relationships.remove(rel)
    for node in list(package.content_types):
        part_name = node.get("PartName", "")
        if "comment" in part_name.lower() or part_name.startswith("/customXml/"):
            package.content_types.remove(node)
    for node in list(package.body):
        package.body.remove(node)

    # Document title (三号 16pt 楷体 centered non-bold)
    title = clean_paragraph(body_proto, "{{document_title}}", size=32, east_asia="楷体")
    for rp in title.findall("w:r/w:rPr", NS):
        set_prop(rp, "b", val=0)
        set_prop(rp, "bCs", val=0)
    set_prop(title.find("w:pPr", NS), "jc", val="center")
    package.body.append(title)

    def p(text, size=18):
        return clean_paragraph(body_proto, text, size=size)

    package.body.append(p("{{HOME_CONTENT}}"))

    # 12-column title block matching 首页 grid, with {{title_subject}} (E45)
    column_weights = (295, 261, 508, 530, 257, 257, 570, 429, 330, 500, 500, 557)
    revision_values = ["{{document_version}}", "/", "新归档", "{{archive_month}}"]
    header_values = ["版本", "更改方式", "更改单号", "日期"]
    rows = [
        tuple(TableCell(revision_values[i] if i < 4 else "", i, 1) for i in range(12)),
        tuple(TableCell("", i, 1) for i in range(12)),
        tuple(TableCell(header_values[i - 8] if i >= 8 else "", i, 1) for i in range(12)),
        (
            TableCell("拟制", 0, 2),
            TableCell("{{drafter}}", 2, 2),
            TableCell("{{title_subject}}", 4, 4, 3),
            TableCell("上海正泰电源系统有限公司", 8, 4, 3),
        ),
        (TableCell("审核", 0, 2), TableCell("{{reviewer_1}}", 2, 2)),
        (TableCell("审核", 0, 2), TableCell("{{reviewer_2}}", 2, 2)),
        (
            TableCell("审核", 0, 2),
            TableCell("{{reviewer_3}}", 2, 2),
            TableCell("编码", 4, 4),
            TableCell("页码", 8, 4),
        ),
        (
            TableCell("标准化", 0, 2),
            TableCell("{{standardizer}}", 2, 2),
            TableCell("{{document_code}}", 4, 4, 2),
            TableCell("所属产品", 8, 2, 2),
            TableCell("{{product_line}}", 10, 2, 2),
        ),
        (TableCell("批准", 0, 2), TableCell("{{approver}}", 2, 2)),
    ]
    proto = sanitize_table(copy.deepcopy(source_table), 18)
    props = proto.find("w:tblPr", NS)
    prototypes = SimpleNamespace(
        table_props=props,
        header_row=proto.findall("w:tr", NS)[0],
        body_row=proto.findall("w:tr", NS)[1],
    )
    renderer = _Builder(
        package,
        {"heading_numbering": {"num_id": "9100", "ilvl_by_level": {}}, "list_abstract_nums": {}},
        prototypes,
        body_proto,
    )
    approval = renderer.table(Table(column_weights, tuple(rows), 0))
    for cell in approval.xpath(".//w:tc", namespaces=NS):
        set_prop(cell.find("w:tcPr", NS), "vAlign", val="center")
        for cp in cell.findall("w:p", NS):
            set_prop(cp.find("w:pPr", NS), "jc", val="center")

    # Live PAGE / NUMPAGES fields in title block
    page_cell = approval.findall("w:tr", NS)[6].findall("w:tc", NS)[3]
    page_p = page_cell.find("w:p", NS)
    for n in list(page_p):
        if n.tag != q("w", "pPr"):
            page_p.remove(n)
    E.SubElement(E.SubElement(page_p, q("w", "r")), q("w", "t")).text = "第 "
    field(page_p, "PAGE")
    E.SubElement(E.SubElement(page_p, q("w", "r")), q("w", "t")).text = " 页 共 "
    field(page_p, "NUMPAGES")
    E.SubElement(E.SubElement(page_p, q("w", "r")), q("w", "t")).text = " 页"

    # Inline CHINT logo from case DOCX
    company = approval.findall("w:tr", NS)[3].findall("w:tc", NS)[3]
    logo_data = package.entries.get("word/media/image1.png")
    rid = None
    if logo_data:
        with tempfile.TemporaryDirectory() as temp:
            logo = Path(temp) / "logo.png"
            logo.write_bytes(logo_data)
            rid, media_name = package.add_image(logo)
        image_p = p("")
        set_prop(image_p.find("w:pPr", NS), "jc", val="center")
        run = E.SubElement(image_p, q("w", "r"))
        run.append(_drawing(package, rid, media_name, 1_500_000, 500_000))
        company.insert(1, image_p)

    # Bookmark title block on page 1
    first_paragraph = approval.find("w:tr/w:tc/w:p", NS)
    start = E.Element(q("w", "bookmarkStart"))
    start.set(q("w", "id"), "9003")
    start.set(q("w", "name"), "PlanTitleBlock")
    end = E.Element(q("w", "bookmarkEnd"))
    end.set(q("w", "id"), "9003")
    first_paragraph.insert(1, start)
    first_paragraph.append(end)

    approval_rows = approval.findall("w:tr", NS)
    for index, row in enumerate(approval_rows):
        row_props = row.find("w:trPr", NS)
        if row_props is None:
            row_props = E.Element(q("w", "trPr"))
            row.insert(0, row_props)
        set_prop(row_props, "cantSplit")
        for paragraph in row.findall("w:tc/w:p", NS):
            set_prop(
                paragraph.find("w:pPr", NS),
                "keepNext",
                val=0 if index == len(approval_rows) - 1 else 1,
            )

    # Body anchors + prototypes region
    package.body.append(p("{{SUMMARY_PAGE}}"))
    package.body.append(p("{{BODY_CONTENT}}"))
    package.body.append(p("{{PROTOTYPES_BEGIN}}"))
    for key, level, font_size, is_bold in [
        ("h1", 1, 24, True),
        ("h2", 2, 24, True),
        ("h3", 3, 21, False),
        ("h4", 4, 21, False),
    ]:
        heading_para = clean_paragraph(
            body_proto,
            "{{PROTO:" + key + "}}",
            size=font_size,
            bold=is_bold,
            heading=level,
            after=120,
            line=360,
        )
        if level in (1, 2):
            set_prop(heading_para.find("w:pPr", NS), "jc", val="both")
        package.body.append(heading_para)
    for key in ["body", "indent", "list", "note"]:
        para = clean_paragraph(
            body_proto,
            "{{PROTO:" + key + "}}",
            size=21,
            after=120,
            line=360,
        )
        if key in {"body", "note"}:
            set_prop(para.find("w:pPr", NS), "ind", left=210, firstLine=420)
        if key == "indent":
            set_prop(para.find("w:pPr", NS), "ind", left=945, firstLine=0)
        package.body.append(para)
    for row in list(table_proto.findall("w:tr", NS))[2:]:
        table_proto.remove(row)
    package.body.append(table_proto)
    package.body.append(p("{{PROTOTYPES_END}}"))

    # Footers: default footer = centered page number; first footer = title block + vertical 电子文件名
    for n in section.findall("w:headerReference", NS) + section.findall("w:footerReference", NS):
        section.remove(n)
    footer_rel = next(
        rel for rel in package.relationships if rel.get("Type", "").endswith("/footer")
    )
    footer_path = "word/" + footer_rel.get("Target")
    footer = package.part(footer_path)
    for n in list(footer):
        footer.remove(n)
    fp = p("第 ")
    set_prop(fp.find("w:pPr", NS), "jc", val="center")
    field(fp, "PAGE")
    E.SubElement(E.SubElement(fp, q("w", "r")), q("w", "t")).text = " 页 共 "
    field(fp, "NUMPAGES")
    E.SubElement(E.SubElement(fp, q("w", "r")), q("w", "t")).text = " 页"
    footer.append(fp)
    fr = E.Element(q("w", "footerReference"))
    fr.set(q("w", "type"), "default")
    fr.set(q("r", "id"), footer_rel.get("Id"))
    section.insert(0, fr)

    first_footer_rel = ensure_second_footer(package, footer_rel)
    first_footer_path = "word/" + first_footer_rel.get("Target")
    first_footer = package.part(first_footer_path)
    for node in list(first_footer):
        first_footer.remove(node)
    first_footer.append(approval)

    filename_label = vml_margin_label(
        name="PlanFilename",
        left=4.0,
        top=565.0,
        height=205.0,
        runs=[("电子文件名：", None), ("{{document_number}}", "FF0000")],
    )
    filename_paragraph = p("")
    set_prop(
        filename_paragraph.find("w:pPr", NS),
        "spacing",
        before=0,
        after=0,
        line=225,
        lineRule="exact",
    )
    E.SubElement(filename_paragraph, q("w", "r")).append(filename_label)
    first_footer.append(filename_paragraph)
    first_reference = E.Element(q("w", "footerReference"))
    first_reference.set(q("w", "type"), "first")
    first_reference.set(q("r", "id"), first_footer_rel.get("Id"))
    section.insert(1, first_reference)

    if section.find("w:titlePg", NS) is None:
        cols = section.find("w:cols", NS)
        title_page = E.Element(q("w", "titlePg"))
        cols.addnext(title_page)

    if logo_data and rid:
        logo_rel = next(rel for rel in package.relationships if rel.get("Id") == rid)
        footer_rels = E.Element(q("pr", "Relationships"), nsmap={None: NS["pr"]})
        footer_rels.append(copy.deepcopy(logo_rel))
        rel_path = "word/_rels/" + Path(first_footer_path).name + ".rels"
        package.entries[rel_path] = E.tostring(
            footer_rels, xml_declaration=True, encoding="UTF-8", standalone=True
        )
        package.relationships.remove(logo_rel)

    # Header: absolute paper-positioned outer frame + portable VML copyright label on all pages
    header_rel = next(
        rel for rel in package.relationships if rel.get("Type", "").endswith("/header")
    )
    header = package.part("word/" + header_rel.get("Target"))
    for child in list(header):
        header.remove(child)
    frame_paragraph = p("")
    set_prop(
        frame_paragraph.find("w:pPr", NS),
        "spacing",
        before=0,
        after=0,
        line=20,
        lineRule="exact",
    )
    run = E.SubElement(frame_paragraph, q("w", "r"))
    pict = E.SubElement(run, q("w", "pict"))
    vns = "urn:schemas-microsoft-com:vml"
    ons = "urn:schemas-microsoft-com:office:office"
    w10ns = "urn:schemas-microsoft-com:office:word"
    frame = E.SubElement(
        pict, "{" + vns + "}rect", nsmap={"v": vns, "o": ons, "w10": w10ns}
    )
    frame.set("id", "PlanPageFrame")
    width = int(size.get(q("w", "w"))) / 20 - frame_left - frame_right
    height = int(size.get(q("w", "h"))) / 20 - frame_top - frame_bottom
    frame.set(
        "style",
        f"position:absolute;margin-left:{frame_left:.2f}pt;margin-top:{frame_top:.2f}pt;"
        f"width:{width:.2f}pt;height:{height:.2f}pt;z-index:-251654144;"
        "mso-position-horizontal-relative:page;mso-position-vertical-relative:page",
    )
    frame.set("filled", "f")
    frame.set("strokecolor", "#000000")
    frame.set("strokeweight", "1.5pt")
    frame.set("{" + ons + "}allowincell", "f")
    frame.set("{" + ons + "}allowoverlap", "t")
    wrap = E.SubElement(frame, "{" + w10ns + "}wrap")
    wrap.set("type", "none")
    wrap.set("anchorx", "page")
    wrap.set("anchory", "page")
    header.append(frame_paragraph)

    copyright_label = vml_margin_label(
        name="PlanCopyright",
        left=4.7,
        top=74.0,
        height=104.25,
        runs=[("版权所有：侵权必究", None)],
    )
    E.SubElement(frame_paragraph, q("w", "r")).append(copyright_label)
    for kind in ("default", "first", "even"):
        reference = E.Element(q("w", "headerReference"))
        reference.set(q("w", "type"), kind)
        reference.set(q("r", "id"), header_rel.get("Id"))
        section.insert(0, reference)
    package.body.append(section)

    # Unified heading & list numbering (9100 headings, 9201 decimal, 9202 letter, 9203 bullet, 9204 circle)
    numbering = package.part("word/numbering.xml")
    heading_layouts = [
        (425, 425, 24, True),   # 1.
        (630, 630, 24, True),   # 5.1.
        (960, 750, 21, False),  # 5.1.1.
        (1320, 900, 21, False), # 5.1.1.1.
    ]
    list_defs = [
        (
            "9100",
            [
                ("decimal", ".".join("%" + str(i + 1) for i in range(level + 1)) + ".")
                for level in range(4)
            ],
            None,
        ),
        ("9201", [("decimal", "%1)"), ("lowerLetter", "%2)")], 945),
        ("9202", [("lowerLetter", "%1."), ("lowerLetter", "%2)")], 1260),
        ("9203", [("bullet", "●"), ("lowerLetter", "%2)")], 945),
        ("9204", [("decimalEnclosedCircle", "%1"), ("lowerLetter", "%2)")], 1260),
    ]
    for aid, styles, base_left in list_defs:
        # Remove any conflicting abstractNum with same id
        for existing in numbering.findall(f"w:abstractNum[@w:abstractNumId='{aid}']", NS):
            numbering.remove(existing)
        abstract = E.Element(q("w", "abstractNum"))
        abstract.set(q("w", "abstractNumId"), aid)
        for level, (fmt, text) in enumerate(styles):
            lvl = E.SubElement(abstract, q("w", "lvl"))
            lvl.set(q("w", "ilvl"), str(level))
            set_prop(lvl, "start", val=1)
            set_prop(lvl, "numFmt", val=fmt)
            set_prop(lvl, "lvlText", val=text)
            set_prop(lvl, "lvlJc", val="left")
            pp = E.SubElement(lvl, q("w", "pPr"))
            if aid == "9100":
                text_left, hanging, sz, is_bold = heading_layouts[level]
                tabs = set_prop(pp, "tabs")
                set_prop(tabs, "tab", val="num", pos=text_left)
                set_prop(pp, "ind", left=text_left, hanging=hanging)
                suffix = E.Element(q("w", "suff"))
                suffix.set(q("w", "val"), "tab")
                lvl.find("w:lvlText", NS).addprevious(suffix)
            else:
                text_left = base_left + (315 if level else 0)
                set_prop(pp, "ind", left=text_left, hanging=315)
                tabs = set_prop(pp, "tabs")
                set_prop(tabs, "tab", val="num", pos=text_left)
                pp.find("w:ind", NS).addprevious(tabs)
                suffix = E.Element(q("w", "suff"))
                suffix.set(q("w", "val"), "tab")
                lvl.find("w:lvlText", NS).addprevious(suffix)
            rp = E.SubElement(lvl, q("w", "rPr"))
            set_prop(
                rp,
                "rFonts",
                ascii="Times New Roman",
                hAnsi="Times New Roman",
                eastAsia="宋体",
            )
            if aid == "9100":
                _, _, sz, is_bold = heading_layouts[level]
                if is_bold:
                    set_prop(rp, "b")
                    set_prop(rp, "bCs")
                else:
                    set_prop(rp, "b", val=0)
                    set_prop(rp, "bCs", val=0)
                set_prop(rp, "sz", val=sz)
                set_prop(rp, "szCs", val=sz)
            else:
                set_prop(rp, "sz", val=21)
                set_prop(rp, "szCs", val=21)
        numbering.insert(0, abstract)

    for existing_num in numbering.findall("w:num[@w:numId='9100']", NS):
        numbering.remove(existing_num)
    num = E.SubElement(numbering, q("w", "num"))
    num.set(q("w", "numId"), "9100")
    set_prop(num, "abstractNumId", val="9100")

    if "docProps/core.xml" in package.entries:
        core = package.part("docProps/core.xml")
        for node in list(core):
            core.remove(node)
    package.prune_orphan_media()

    out.mkdir(parents=True, exist_ok=True)
    master = out / "master.docx"
    package.save(master)
    master_sha = hashlib.sha256(master.read_bytes()).hexdigest()
    manifest = {
        "template_key": template_key,
        "version": "1",
        "manifest_version": "1",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "master_sha256": master_sha,
        "fields": FIELDS,
        "heading_numbering": {
            "num_id": "9100",
            "ilvl_by_level": {1: 0, 2: 1, 3: 2, 4: 3},
        },
        "list_abstract_nums": {
            "decimal": "9201",
            "letter": "9202",
            "bullet": "9203",
            "circle": "9204",
        },
        "floating_drawings": 0,
        "table_header_bold": False,
        "input": {
            "revision_sheet": "版本修改记录",
            "ignored_sheets": ["填写说明", "首页"],
        },
    }
    (out / "manifest.yaml").write_text(
        yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    print(f"Built {template_key}: {master} (sha256={master_sha[:12]})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--aio-source",
        type=Path,
        default=ROOT
        / "SOP_case"
        / "All in One 测试方案案例"
        / "ENO德国2期1.6MW3.34MWh储能项目测试需求A0.docx",
    )
    parser.add_argument(
        "--battery-source",
        type=Path,
        default=ROOT
        / "SOP_case"
        / "电池箱测试方案案例"
        / "VSAR德国1期5MWh电池箱测试需求A0.docx",
    )
    args = parser.parse_args()
    build(
        args.aio_source,
        ROOT / "templates" / "aio-test-plan" / "v1",
        template_key="aio-test-plan",
    )
    build(
        args.battery_source,
        ROOT / "templates" / "battery-box-test-plan" / "v1",
        template_key="battery-box-test-plan",
    )


if __name__ == "__main__":
    main()
