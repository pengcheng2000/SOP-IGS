"""Build standard input-template.xlsx files for All in One and Battery Box test plans.

    python -X utf8 tools/build_product_plan_templates.py

Derives committed standard templates from the private case workbooks in SOP_case/
(not committed to git), applying confirmed repairs, J-column format annotations,
首页 named ranges (including row 52 电子文件名), and a 填写说明 sheet.
"""

from __future__ import annotations

import argparse
from copy import copy as shallow_copy
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
PARSER_VERSION = "product-plan-v1"
FORMAT_COLUMN = 10  # J
FORMAT_FILL = PatternFill("solid", fgColor="FFF2CC")

HOME_FIELDS = {
    "document_title": "A1",
    "scope_text": "A6",
    "document_version": "A42",
    "archive_month": "D42",
    "drafter": "C45",
    "reviewer_1": "C46",
    "reviewer_2": "C47",
    "reviewer_3": "C48",
    "standardizer": "C49",
    "approver": "C50",
    "title_subject": "E45",
    "document_code": "E49",
    "product_line": "K49",
    "document_number": "C52",
}

FORMATS = [
    ("段落", "普通正文，首行缩进两个字符。", "一体机符合尺寸：长*宽*高…"),
    ("缩进段落", "挂在上一个列表项下面的说明文字（缩进更多），不会打断列表编号。", "列表项「800V回路」下面的测试电压"),
    ("列表", "编号列表 1) 2) 3)，同小节内经过说明、图片、表格或字母子项后继续编号。", "按照“布线表”核对各柜的线缆敷设正确"),
    ("字母列表", "字母列表 a. b. c.", "GB项目：L1（黄）…"),
    ("符号列表", "圆点列表 ●", "上电前确认断路器…"),
    ("子列表", "挂在上一个列表项下的二级列表 a) b)。", ""),
    ("圆圈列表", "圆圈子列表 ① ② ③。", ""),
    ("四级标题", "5.x.y.z 小标题（需要先有 A 列三级标题）。", "BMS与PCS簇级通讯检查"),
    ("注意", "以 ★ 开头的注意事项（★ 自动添加）。", "测试前确保电源处于断开状态。"),
    ("表头", "表格的表头行，可以有多行；合并单元格会按原样合并。", "测试部位 / 要求 / 绝缘电阻 / 耐压测试"),
    ("表格", "表格的数据行。连续的「表头」「表格」行组成一张表。", ""),
    ("图片", "仅包含图片的行（正文行附带图片也会自动输出，表格内图片按锚点放入单元格）。", ""),
]


def _copy_cell_style(src, dst) -> None:
    if src.has_style:
        dst.font = shallow_copy(src.font)
        dst.fill = shallow_copy(src.fill)
        dst.border = shallow_copy(src.border)
        dst.alignment = shallow_copy(src.alignment)
        dst.number_format = src.number_format


def _shift_merges_and_images_on_insert(ws, insert_at: int, amount: int = 1) -> None:
    """Insert rows while preserving merged cell ranges and image anchors accurately."""
    old_merges = list(ws.merged_cells.ranges)
    for rng in old_merges:
        ws.unmerge_cells(str(rng))
    ws.insert_rows(insert_at, amount=amount)
    for rng in old_merges:
        min_col, min_row, max_col, max_row = rng.bounds
        if min_row >= insert_at:
            min_row += amount
            max_row += amount
        elif max_row >= insert_at:
            max_row += amount
        ws.merge_cells(
            start_row=min_row, start_column=min_col, end_row=max_row, end_column=max_col
        )
    for img in getattr(ws, "_images", []):
        anchor = img.anchor
        if hasattr(anchor, "_from") and anchor._from.row + 1 >= insert_at:
            anchor._from.row += amount
        if hasattr(anchor, "to") and anchor.to is not None and anchor.to.row + 1 >= insert_at:
            anchor.to.row += amount


def _shift_range_right(ws, min_row: int, max_row: int, min_col: int, max_col: int, cols: int = 1) -> None:
    """Move a rectangular block (values, styles, merges) to the right without leaving stale merges."""
    affected_merges = []
    for rng in list(ws.merged_cells.ranges):
        c1, r1, c2, r2 = rng.bounds
        if r1 >= min_row and r2 <= max_row and c1 >= min_col and c2 <= max_col:
            affected_merges.append((c1, r1, c2, r2))
            ws.unmerge_cells(str(rng))
    for r in range(min_row, max_row + 1):
        for c in range(max_col, min_col - 1, -1):
            src = ws.cell(r, c)
            dst = ws.cell(r, c + cols)
            dst.value = src.value
            _copy_cell_style(src, dst)
            src.value = None
            src.border = Border()
            src.fill = PatternFill(fill_type=None)
    for c1, r1, c2, r2 in affected_merges:
        ws.merge_cells(
            start_row=r1, start_column=c1 + cols, end_row=r2, end_column=c2 + cols
        )


def _setup_home(wb, *, document_number: str, instrument_fixes: dict[int, str], scope: str | None = None, references: str | None = None) -> None:
    home = wb["首页"]
    if scope is not None:
        home["A6"] = scope
    if references is not None:
        home["A7"] = references
    for row, value in instrument_fixes.items():
        home.cell(row, 10, value)
    for row in range(15, 35):
        home.cell(row, 10).number_format = "@"

    # Row 52: independent required 电子文件名 input (same location as boost)
    for rng in list(home.merged_cells.ranges):
        if rng.min_row == 52 and rng.max_row == 52:
            home.unmerge_cells(str(rng))
    home.merge_cells("A52:B52")
    home.merge_cells("C52:L52")
    home["A52"] = "电子文件名"
    home["A52"].font = Font(name="宋体", size=11, bold=True)
    home["A52"].alignment = Alignment(horizontal="center", vertical="center")
    home["C52"] = document_number
    home["C52"].font = Font(name="宋体", size=11)
    home["C52"].fill = FORMAT_FILL
    home["C52"].alignment = Alignment(wrap_text=True, vertical="center")
    home["C52"].number_format = "@"
    home["C52"].comment = Comment("必填，独立于编码；用于 Word 首页左下竖排电子文件名标识。留空时也可在网页补填。", "SOP-IGS")
    thin = Side(style="thin")
    for col in range(1, 13):
        home.cell(52, col).border = Border(left=thin, right=thin, top=thin, bottom=thin)
    home.row_dimensions[52].height = 24

    # Named ranges
    for name in list(wb.defined_names.keys()):
        if name.startswith("sop_"):
            del wb.defined_names[name]
    wb.defined_names.add(DefinedName("sop_template_version", attr_text="'填写说明'!$B$1"))
    wb.defined_names.add(DefinedName("sop_home", attr_text="'首页'!$A$1"))
    for key, area in {
        "references": "$A$7",
        "environment": "$C$9:$J$10",
        "instruments": "$C$14:$J$34",
    }.items():
        wb.defined_names.add(DefinedName("sop_" + key, attr_text=f"'首页'!{area}"))
    for key, address in HOME_FIELDS.items():
        col_str = "".join(ch for ch in address if ch.isalpha())
        row_str = "".join(ch for ch in address if ch.isdigit())
        wb.defined_names.add(DefinedName("sop_" + key, attr_text=f"'首页'!${col_str}${row_str}"))


def _add_instructions(wb, product_label: str) -> None:
    if "填写说明" in wb.sheetnames:
        del wb["填写说明"]
    sheet = wb.create_sheet("填写说明", 0)
    sheet.sheet_properties.tabColor = "0F766E"
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 62
    sheet.column_dimensions["C"].width = 44
    bold = Font(bold=True)
    title = Font(bold=True, size=14)
    wrap = Alignment(wrap_text=True, vertical="top")
    rows: list[tuple[str, str, str]] = [
        (f"{product_label}测试方案 · 填写说明", PARSER_VERSION, ""),
        ("", "", ""),
        ("整体规则", "", ""),
        (
            "首页与缺项补填",
            (
                "首页填写文档标题、适用范围、全部参考文献、测试环境、仪器明细、标题栏信息及第52行电子文件名。"
                "Excel 已填写的信息系统会直接读取；未填写的字段（如签署人或电子文件名）可在上传后的网页中补齐。"
            ),
            "",
        ),
        (
            "工作表与分页",
            (
                "每张测试工作表 = 报告第 5 章下的一个二级章节（工作表名即章节标题，顺序即 5.1、5.2… 顺序；删除工作表即删除该章）。"
                "Word 第 1 页为首页（1～4 章 + 标题栏），第 2 页为独立目录页（5. 调试项目汇总表），第 3 页起正文连续排版，末尾生成第 6 章「版本修改记录」（读取自「版本修改记录」工作表）。"
            ),
            "",
        ),
        (
            "A 列",
            "三级标题（5.x.y）。同一个标题下有多行内容时，可将 A 列纵向合并覆盖这些行；不需要三级标题的章节，A 列留空（或直接写正文并在 J 列标格式）。",
            "",
        ),
        (
            "B–I 列",
            "正文与表格内容。表格统一写在 B–I 列，合并单元格（跨行/跨列）和单元格内图片均会按原样输出。",
            "",
        ),
        (
            "J 列 格式",
            "每个有内容的行请在 J 列选择格式（下拉选择）；J 列留空默认按「段落」处理。未包含格式标注的旧表会被拒绝上传。",
            "",
        ),
        ("", "", ""),
        ("格式一览", "含义", "示例"),
        *FORMATS,
        ("", "", ""),
        ("进阶写法", "", ""),
        (
            "一行多个条目",
            "一行内多个单元格要分别成为不同条目时，格式用 + 连接，从左到右依次对应非空单元格，例如「四级标题+列表」「列表+缩进段落」。",
            "",
        ),
        (
            "标签：说明",
            "一行内多个单元格且只写一个格式时，自动拼接为「第一格：其余各格」。",
            "",
        ),
        (
            "A 列写正文",
            "若某行只有 A 列有文字且 J 列填了非空格式，则 A 列文字按正文内容输出，不作为三级标题。",
            "",
        ),
        (
            "列表续号",
            "同一标题小节内，数字列表经过正文、缩进段落、图片、表格或字母子项后继续编号；遇到新标题时重置。新数字父项下的字母列表从 a. 重新开始。",
            "",
        ),
        (
            "命名区域",
            "请勿删除「填写说明!B1」的版本标识及首页的 sop_* 命名区域；在首页表格内增删行时，命名区域会自动跟随。",
            "",
        ),
    ]
    for index, (a, b, c) in enumerate(rows, start=1):
        for col, value in enumerate((a, b, c), start=1):
            cell = sheet.cell(index, col, value)
            cell.alignment = wrap
        if a in {"整体规则", "格式一览", "进阶写法"}:
            for col in (1, 2, 3):
                sheet.cell(index, col).font = bold
                sheet.cell(index, col).fill = PatternFill("solid", fgColor="D9EAD3")
        elif a:
            sheet.cell(index, 1).font = bold
    sheet["A1"].font = title
    sheet["B1"].font = Font(color="666666")


def _style_format_column(ws, formats: dict[int, str]) -> None:
    for row, value in formats.items():
        ws.cell(row, FORMAT_COLUMN, value)
    last = max(ws.max_row, 1) + 40
    validation = DataValidation(
        type="list",
        formula1='"' + ",".join(name for name, _, _ in FORMATS) + '"',
        allow_blank=True,
        showErrorMessage=False,
        promptTitle="格式",
        prompt="选择该行格式；一行多个条目时用 + 连接，例如：四级标题+列表",
        showInputMessage=True,
    )
    ws.add_data_validation(validation)
    validation.add(f"J1:J{last}")
    ws.column_dimensions["J"].width = 22
    for row in range(1, ws.max_row + 1):
        cell = ws.cell(row, FORMAT_COLUMN)
        cell.fill = FORMAT_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws["J1"].comment = Comment(
        "J 列「格式」：每个有内容的行都要填写。\n点单元格从下拉选择；多条目用 + 连接。\n详见「填写说明」。",
        "SOP-IGS",
    )


def build_aio(source: Path, out: Path) -> None:
    wb = load_workbook(source)
    _add_instructions(wb, "All in One")
    _setup_home(
        wb,
        document_number="201050164 MTR",
        instrument_fixes={19: "1/1", 21: "3/3/1", 23: "1/1/1"},
    )

    # 1. 外观检查: fix product wording from case Word
    ws = wb["外观检查"]
    if ws["B1"].value and "升压一体机符合尺寸" in str(ws["B1"].value):
        ws["B1"] = str(ws["B1"].value).replace("升压一体机符合尺寸", "一体机符合尺寸", 1)

    # 2. 防水测试: fix product wording from case Word
    ws = wb["防水测试"]
    if ws["A2"].value:
        ws["A2"] = str(ws["A2"].value).replace("关闭电池箱的门", "关闭集装箱的门", 1)
    if ws["A3"].value:
        ws["A3"] = str(ws["A3"].value).replace("升压一体机", "一体机", 1)

    # 3. 绝缘电阻与耐压测试: fix duplicated sentence in C42
    ws = wb["绝缘电阻与耐压测试"]
    c42 = str(ws["C42"].value or "")
    dup = "拆除FU1～3熔丝1端处的采样线，线缆两头金属裸露部分使用绝缘胶带缠绕；"
    if c42.endswith(dup):
        ws["C42"] = c42[: -len(dup)].strip()

    # 4. 互感器极性测试: lay out rows 12..17 as list + letter items in column B (same as Boost)
    ws = wb["互感器极性测试"]
    labels = {12: str(ws["A12"].value).strip(), 14: str(ws["A14"].value).strip()}
    cells = {r: str(ws.cell(r, 2).value).strip() for r in (12, 13, 14, 15)}
    for rng in list(ws.merged_cells.ranges):
        if str(rng) in {"A12:A13", "A14:A15"}:
            ws.unmerge_cells(str(rng))
    for r in range(12, 18):
        ws.cell(r, 1).value = None
        ws.cell(r, 2).value = None
    thin = Side(style="thin")
    med = Side(style="medium")
    layout = {
        12: labels[12].rstrip("：:") + "：",
        13: cells[12],
        14: cells[13],
        15: labels[14].rstrip("：:") + "：",
        16: cells[14],
        17: cells[15],
    }
    for r, text in layout.items():
        cell = ws.cell(r, 2, text)
        ws.row_dimensions[r].height = None
        cell.font = Font(name="宋体", size=11)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = Border(
            left=med,
            right=med,
            top=med if r == 12 else thin,
            bottom=med if r == 17 else thin,
        )

    # 5. 系统功能测试:
    # - format signal address column C40:C55 as 0.0
    # - separate B70 ("PCS 参数相关设置") and B82 ("PCS 地址相关设置...") onto their own list rows above their tables
    # - clean B182 newline inside list item label
    ws = wb["系统功能测试"]
    for r in range(40, 56):
        if isinstance(ws.cell(r, 3).value, (int, float)):
            ws.cell(r, 3).number_format = "0.0"

    # Insert row before old R82 first (higher row index first so R70 index doesn't change!)
    pcs_addr_label = " ".join(str(ws["B82"].value or "").split())
    for rng in list(ws.merged_cells.ranges):
        if str(rng) == "B82:B92":
            ws.unmerge_cells(str(rng))
    ws["B82"] = None
    _shift_merges_and_images_on_insert(ws, 82, 1)
    ws.cell(82, 2, pcs_addr_label.rstrip("：:") + "：")
    ws.cell(82, 2).font = Font(name="宋体", size=11)
    ws.cell(82, 2).alignment = Alignment(wrap_text=True, vertical="center")

    # Insert row before old R70
    pcs_param_label = " ".join(str(ws["B70"].value or "").split())
    for rng in list(ws.merged_cells.ranges):
        if str(rng) == "B70:B81":
            ws.unmerge_cells(str(rng))
    ws["B70"] = None
    _shift_merges_and_images_on_insert(ws, 70, 1)
    ws.cell(70, 2, pcs_param_label.rstrip("：:") + "：")
    ws.cell(70, 2).font = Font(name="宋体", size=11)
    ws.cell(70, 2).alignment = Alignment(wrap_text=True, vertical="center")

    # Clean newline inside B184 (old B182 + 2)
    if ws["B184"].value:
        ws["B184"] = "".join(line.strip() for line in str(ws["B184"].value).splitlines())

    # 6. 软件版本: move table A3:B11 -> B3:C11 so column A remains heading-only
    ws = wb["软件版本"]
    _shift_range_right(ws, 3, 11, 1, 2, cols=1)
    ws.column_dimensions["B"].width = max(ws.column_dimensions["B"].width or 14, 16)
    ws.column_dimensions["C"].width = max(ws.column_dimensions["C"].width or 24, 30)

    # 7. 测试收尾: strip manual "1) " prefix on A1
    ws = wb["测试收尾"]
    if ws["A1"].value and str(ws["A1"].value).lstrip().startswith("1)"):
        ws["A1"] = str(ws["A1"].value).lstrip()[2:].strip()

    # Apply J-column formats for every chapter sheet
    aio_formats: dict[str, dict[int, str]] = {
        "调试中的注意事项": {1: "段落"},
        "外观检查": {r: "段落" for r in range(1, 8)},
        "接线正确性测试": {
            1: "段落",
            2: "段落",
            3: "列表",
            4: "列表",
            5: "列表",
            6: "字母列表",
            7: "字母列表",
            8: "字母列表",
            9: "字母列表",
        },
        "防水测试": {1: "段落", 2: "列表", 3: "列表", 4: "列表"},
        "接地连续性测试": {1: "段落"},
        "绝缘电阻与耐压测试": {
            1: "段落",
            2: "段落",
            3: "列表+缩进段落",
            4: "缩进段落",
            5: "列表+缩进段落",
            6: "缩进段落",
            7: "列表+缩进段落",
            8: "缩进段落",
            9: "列表+缩进段落",
            10: "表头",
            11: "表头",
            12: "表格",
            13: "表格",
            14: "表格",
            **{r: "段落" for r in range(15, 20)},
            20: "表头",
            21: "表头",
            22: "表格",
            23: "表格",
            24: "列表+缩进段落",
            25: "缩进段落",
            26: "缩进段落",
            27: "缩进段落",
            28: "表头",
            29: "表头",
            30: "表格",
            31: "表格",
            32: "列表+缩进段落",
            33: "缩进段落",
            34: "缩进段落",
            35: "缩进段落",
            36: "表头",
            37: "表头",
            38: "表格",
            39: "表格",
            40: "段落",
            41: "列表+字母列表",
            42: "字母列表",
            43: "缩进段落",
            44: "缩进段落",
            45: "列表+字母列表",
            46: "字母列表",
            47: "缩进段落",
            48: "缩进段落",
            49: "表头",
            50: "表头",
            51: "表格",
            52: "表格",
        },
        "互感器极性测试": {
            1: "段落",
            2: "图片",
            12: "列表",
            13: "字母列表",
            14: "字母列表",
            15: "列表",
            16: "字母列表",
            17: "字母列表",
        },
        "系统功能测试": {
            1: "符号列表",
            2: "符号列表",
            3: "符号列表",
            **{r: "列表" for r in range(4, 15)},
            15: "段落",
            **{r: "列表" for r in range(16, 20)},
            20: "表头",
            **{r: "表格" for r in range(21, 26)},
            26: "列表",
            27: "列表",
            28: "段落",
            29: "段落",
            30: "表头",
            **{r: "表格" for r in range(31, 38)},
            38: "段落",
            39: "表头",
            **{r: "表格" for r in range(40, 60)},
            60: "图片",
            61: "段落+列表",
            62: "列表",
            63: "符号列表",
            64: "符号列表",
            **{r: "列表" for r in range(65, 69)},
            69: "段落",
            70: "列表",
            **{r: "表格" for r in range(71, 83)},
            83: "列表",
            84: "表头",
            85: "表头",
            86: "表头",
            **{r: "表格" for r in range(87, 95)},
            95: "段落",
            **{r: "表格" for r in range(96, 113)},
            **{r: "列表" for r in range(113, 119)},
            119: "表头",
            120: "表格",
            121: "四级标题+列表",
            122: "列表",
            123: "列表",
            124: "图片",
            125: "四级标题+列表",
            126: "列表",
            127: "列表",
            128: "图片",
            129: "列表",
            130: "图片",
            131: "四级标题+段落",
            132: "四级标题+列表",
            133: "列表",
            **{r: "列表" for r in range(134, 138)},
            138: "图片",
            139: "列表",
            140: "图片",
            141: "列表",
            142: "图片",
            143: "列表",
            144: "表头",
            **{r: "表格" for r in range(145, 151)},
            151: "符号列表",
            152: "符号列表",
            153: "符号列表",
            **{r: "列表" for r in range(154, 159)},
            159: "符号列表",
            **{r: "列表" for r in range(160, 165)},
            165: "段落",
            166: "段落",
            167: "表头",
            **{r: "表格" for r in range(168, 183)},
            183: "列表+缩进段落",
            184: "列表+缩进段落",
            185: "列表+缩进段落",
        },
        "系统联调测试": {
            1: "符号列表",
            2: "符号列表",
            3: "符号列表",
            4: "列表",
            5: "列表",
            6: "列表",
            7: "列表",
            8: "列表+字母列表",
            **{r: "字母列表" for r in range(9, 17)},
        },
        "软件版本": {
            1: "符号列表",
            2: "符号列表",
            3: "表头",
            **{r: "表格" for r in range(4, 12)},
        },
        "悬浮球安装": {1: "段落"},
        "时区、语言及主题设置": {1: "列表", 2: "列表", 3: "列表", 4: "列表"},
        "测试收尾": {1: "列表", 2: "列表"},
    }
    for sheet_name, mapping in aio_formats.items():
        _style_format_column(wb[sheet_name], mapping)

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"Saved AIO template: {out}")


def build_battery_box(source: Path, out: Path) -> None:
    wb = load_workbook(source)
    _add_instructions(wb, "电池箱")
    _setup_home(
        wb,
        document_number="201050143 MTR",
        instrument_fixes={18: "1/1", 21: "3/3/1", 23: "1/2"},
        scope="1.适用范围\n本调试说明适用于VSAR德国储能项目的调试，测试项目不包含PCS升压一体机及EMS调试。",
        references=(
            "2.参考文献\n"
            "  GB/T 7251.1-2023 低压成套开关设备和控制设备 第1部分：总则\n"
            "  GB/T 44026-2024 预制舱式锂离子电池储能系统技术规范\n"
            "  GB/T 36276-2023 电力储能用锂离子电池\n"
            "  GB/T 4208-2017 外壳防护等级（IP代码）\n"
            "  GB/T 1413-2023 集装箱 分类、尺寸和额定质量\n"
            "  5MWh Battery Container电气图\n"
            "  PWER德国(Gronau2)5MWh电池箱测试需求A0"
        ),
    )

    # 1. 防水测试: fix product wording from case Word
    ws = wb["防水测试"]
    if ws["A3"].value:
        ws["A3"] = str(ws["A3"].value).replace("升压一体机", "电池箱", 1)

    # 2. 绝缘电阻与耐压测试: trim trailing newline in A11
    ws = wb["绝缘电阻与耐压测试"]
    if ws["A11"].value:
        ws["A11"] = str(ws["A11"].value).strip()

    # 3. 系统功能测试:
    # - format D26:D33 signal points as 0.0
    # - unmerge B34:B36 (备注) and combine label+desc cleanly so R34 is 段落+列表 and R35..R36 are 列表
    # - strip stray leading "、" in C44
    ws = wb["系统功能测试"]
    for r in range(26, 34):
        if isinstance(ws.cell(r, 4).value, (int, float)):
            ws.cell(r, 4).number_format = "0.0"

    for rng in list(ws.merged_cells.ranges):
        if str(rng) == "B34:B36":
            ws.unmerge_cells(str(rng))
    ws["B34"] = "备注："
    ws["B35"] = None
    ws["B36"] = None
    for r in (34, 35, 36):
        label = str(ws.cell(r, 3).value or "").strip().rstrip("：:")
        desc = str(ws.cell(r, 5).value or "").strip()
        # Unmerge C..D and E..G on this row, merge C..G for clean single-cell list text
        for rng in list(ws.merged_cells.ranges):
            if rng.min_row == r and rng.max_row == r and rng.min_col >= 3:
                ws.unmerge_cells(str(rng))
        ws.cell(r, 3, f"{label}：{desc}")
        ws.cell(r, 5, None)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
        ws.cell(r, 3).alignment = Alignment(wrap_text=True, vertical="center")

    if ws["C44"].value and str(ws["C44"].value).startswith("、"):
        ws["C44"] = str(ws["C44"].value).lstrip("、").strip()

    # 4. 电池箱电气二次保护测试: trim leading space on A2
    ws = wb["电池箱电气二次保护测试"]
    if ws["A2"].value:
        ws["A2"] = str(ws["A2"].value).strip()

    # 5. 电池充放循环测试: shift R5..R12 right by 1 col so 充放电步骤/测试记录 become list items (not L3 headings)
    ws = wb["电池充放循环测试"]
    _shift_range_right(ws, 5, 12, 1, 2, cols=1)
    if ws["C10"].value:
        ws["C10"] = str(ws["C10"].value).strip()

    # 6. 设备版本及参数确认: shift table A5:D10 right by 1 col to B5:E10
    ws = wb["设备版本及参数确认"]
    _shift_range_right(ws, 5, 10, 1, 4, cols=1)
    ws.column_dimensions["B"].width = max(ws.column_dimensions["B"].width or 14, 16)
    ws.column_dimensions["C"].width = max(ws.column_dimensions["C"].width or 20, 22)
    ws.column_dimensions["D"].width = max(ws.column_dimensions["D"].width or 14, 16)
    ws.column_dimensions["E"].width = max(ws.column_dimensions["E"].width or 16, 18)

    bb_formats: dict[str, dict[int, str]] = {
        "外观检查": {r: "段落" for r in range(1, 8)},
        "接线正确性测试": {
            1: "符号列表",
            2: "段落",
            3: "段落",
            4: "列表",
            5: "列表",
            6: "列表",
            7: "字母列表",
            8: "字母列表",
            9: "字母列表",
            10: "字母列表",
        },
        "防水测试": {1: "段落", 2: "列表", 3: "列表", 4: "列表"},
        "接地电阻测试": {1: "段落", 2: "段落"},
        "绝缘电阻与耐压测试": {
            1: "符号列表",
            2: "符号列表",
            3: "段落",
            4: "段落",
            5: "段落",
            6: "段落",
            7: "表头",
            8: "表头",
            9: "表格",
            10: "表格",
            11: "段落",
            12: "段落",
            13: "段落",
            14: "段落",
            15: "表头",
            16: "表头",
            17: "表格",
            18: "表格",
            19: "段落",
            20: "表头",
            21: "表头",
            22: "表格",
            23: "段落",
            24: "段落",
            25: "列表+缩进段落",
            26: "缩进段落",
            27: "列表+缩进段落",
            28: "缩进段落",
            29: "列表+缩进段落",
            30: "表头",
            31: "表头",
            32: "表格",
            33: "表格",
            34: "表格",
        },
        "系统功能测试": {
            1: "列表",
            2: "列表",
            3: "段落",
            4: "段落",
            5: "列表",
            6: "列表",
            7: "列表",
            8: "列表",
            9: "表头",
            **{r: "表格" for r in range(10, 15)},
            15: "段落+段落",
            16: "段落+段落",
            17: "列表",
            18: "列表",
            19: "列表",
            20: "表头",
            **{r: "表格" for r in range(21, 34)},
            34: "段落+列表",
            35: "列表",
            36: "列表",
            37: "四级标题+列表",
            38: "列表",
            39: "列表",
            40: "图片",
            41: "四级标题+段落",
            42: "四级标题+符号列表",
            43: "列表",
            44: "列表",
            45: "图片",
            46: "四级标题+列表",
            47: "列表",
            48: "四级标题+段落",
            **{r: "列表" for r in range(49, 54)},
            54: "符号列表",
            55: "列表",
            56: "列表",
            57: "列表",
            58: "符号列表",
            59: "符号列表",
            60: "表头",
            **{r: "表格" for r in range(61, 76)},
        },
        "电池箱电气二次保护测试": {1: "段落", 2: "段落"},
        "电池充放循环测试": {
            1: "符号列表",
            2: "符号列表",
            3: "符号列表",
            4: "符号列表",
            5: "列表+缩进段落",
            6: "缩进段落",
            7: "列表+字母列表",
            **{r: "字母列表" for r in range(8, 13)},
        },
        "设备版本及参数确认": {
            1: "符号列表",
            2: "符号列表",
            3: "字母列表",
            4: "字母列表",
            5: "表头",
            **{r: "表格" for r in range(6, 11)},
        },
        "悬浮球安装": {1: "段落"},
        "时区、语言等设置": {1: "列表", 2: "列表", 3: "列表", 4: "列表"},
        "测试收尾": {1: "段落"},
    }
    for sheet_name, mapping in bb_formats.items():
        _style_format_column(wb[sheet_name], mapping)

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"Saved BatteryBox template: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--aio-source",
        type=Path,
        default=ROOT / "SOP_case" / "All in One 测试方案案例" / "AIO测试项分类表.xlsx",
    )
    parser.add_argument(
        "--battery-source",
        type=Path,
        default=ROOT / "SOP_case" / "电池箱测试方案案例" / "电池箱测试项分类表.xlsx",
    )
    args = parser.parse_args()
    build_aio(args.aio_source, ROOT / "templates" / "aio-test-plan" / "v1" / "input-template.xlsx")
    build_battery_box(
        args.battery_source,
        ROOT / "templates" / "battery-box-test-plan" / "v1" / "input-template.xlsx",
    )


if __name__ == "__main__":
    main()
