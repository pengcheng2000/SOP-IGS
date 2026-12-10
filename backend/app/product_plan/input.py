"""Explicit product-plan workbook contract (product-plan-v1) for All in One and Battery Box."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

from ..document_common.model import (
    ERROR,
    WARNING,
    Chapter,
    DocumentModel,
    Heading,
    Image,
    ImageRef,
    Issue,
    Item,
    ListBlock,
    ListItem,
    Paragraph,
    Table,
    TableCell,
    _item_to_dict,
)
from ..document_common.workbook import SheetGrid, SheetImage, WorkbookError, coord, read_workbook
from ..services.image_pipeline import process_image

PARSER_VERSION = "product-plan-v1"
HEADING_COLUMN = 1
CONTENT_COLUMNS = range(2, 10)  # B..I
FORMAT_COLUMN = 10  # J
HEADER_LABEL = "格式"
MAX_HEADING_CHARS = 35
HEADING_PREFIX = re.compile(r"^\s*\d+(?:\.\d+)*(?:[、\s]+|\.(?!\d))")

FIELDS = (
    "document_title",
    "scope_text",
    "title_subject",
    "document_number",
    "document_code",
    "document_version",
    "archive_month",
    "product_line",
    "drafter",
    "reviewer_1",
    "reviewer_2",
    "reviewer_3",
    "standardizer",
    "approver",
)

FORMATS = {
    "": "paragraph",
    "段落": "paragraph",
    "缩进段落": "indent",
    "列表": "decimal",
    "字母列表": "letter",
    "符号列表": "bullet",
    "子列表": "sublist",
    "圆圈列表": "circle",
    "四级标题": "h4",
    "注意": "note",
    "表头": "table_header",
    "表格": "table",
    "图片": "image",
}
LIST_KINDS = {"decimal", "letter", "bullet", "circle"}
TABLE_KINDS = {"table_header", "table"}

MIN_COLUMN_WEIGHT = 8.0
MAX_COLUMN_WEIGHT = 44.0

ImageStore = Callable[[SheetImage], ImageRef]


@dataclass(frozen=True)
class ParseResult:
    document: DocumentModel | None
    issues: tuple[Issue, ...]

    @property
    def valid(self) -> bool:
        return self.document is not None and not any(i.severity == ERROR for i in self.issues)

    def summary(self) -> dict:
        if self.document is None:
            return {}
        return {
            **self.document.summary(),
            "field_count": sum(bool(v["value"]) for v in self.document.extra.get("fields", {}).values()),
        }


@dataclass(slots=True)
class _SheetState:
    grid: SheetGrid
    store_image: ImageStore
    issues: list[Issue]
    items: list[Item] = field(default_factory=list)
    list_style: str | None = None
    list_items: list[ListItem] = field(default_factory=list)
    list_src: str = ""
    list_continues: bool = False
    interrupted_list: str | None = None
    table_rows: list[tuple[int, str]] = field(default_factory=list)
    has_level3: bool = False

    def issue(self, severity: str, code: str, message: str, row: int, col: int) -> None:
        self.issues.append(Issue(severity, code, message, self.grid.name, coord(row, col)))

    def flush_list(self) -> None:
        if self.list_style and self.list_items:
            self.items.append(
                ListBlock(self.list_style, tuple(self.list_items), self.list_src, self.list_continues)
            )
        self.list_style = None
        self.list_items = []
        self.list_continues = False

    def image(self, image: SheetImage) -> ImageRef | None:
        try:
            return self.store_image(image)
        except ValueError as exc:
            self.issue(ERROR, getattr(exc, "code", "IMAGE_UNREADABLE"), f"图片无法处理：{exc}", image.row, image.col)
            return None


def _join(values: list[str]) -> str:
    if len(values) <= 1:
        return values[0] if values else ""
    return f"{values[0]}：{'；'.join(values[1:])}"


def _row_content(grid: SheetGrid, row: int) -> list[str]:
    values = []
    for col in CONTENT_COLUMNS:
        if grid.is_covered(row, col):
            continue
        text = grid.text(row, col)
        if text:
            values.append(text)
    return values


def _visual_length(text: str) -> int:
    return sum(2 if ord(char) > 0x2E80 else 1 for char in text)


def _column_weights(grid: SheetGrid, rows: list[int], min_col: int, max_col: int) -> tuple[float, ...]:
    weights = []
    for col in range(min_col, max_col + 1):
        longest = 0
        for row in rows:
            merge = grid.merge_at(row, col)
            if grid.is_covered(row, col) or (merge and merge[3] > merge[1]):
                continue
            for line in grid.text(row, col).split("\n"):
                longest = max(longest, _visual_length(line))
        if longest == 0:
            weights.append(min(max(grid.width(col), MIN_COLUMN_WEIGHT), 30.0))
        else:
            weights.append(min(max(float(longest), MIN_COLUMN_WEIGHT), MAX_COLUMN_WEIGHT))
    return tuple(weights)


def _flush_table(state: _SheetState) -> None:
    rows = state.table_rows
    state.table_rows = []
    if not rows:
        return
    grid = state.grid
    numbers = [row for row, _ in rows]
    first_row, last_row = numbers[0], numbers[-1]
    header_rows = 0
    for _, kind in rows:
        if kind != "table_header":
            break
        header_rows += 1

    columns: set[int] = set()
    for row in numbers:
        for col in CONTENT_COLUMNS:
            merge = grid.merge_at(row, col)
            if grid.text(row, col) or (merge and merge[0] == row and merge[1] == col):
                columns.add(col)
                if merge:
                    columns.update(range(merge[1], min(merge[3], CONTENT_COLUMNS[-1]) + 1))
    for image in grid.images:
        if first_row <= image.row <= last_row and image.col in CONTENT_COLUMNS:
            columns.add(image.col)
    if not columns:
        state.issue(WARNING, "EMPTY_TABLE", "表格行没有内容，已忽略", first_row, FORMAT_COLUMN)
        return
    min_col, max_col = min(columns), max(columns)

    cell_images: dict[tuple[int, int], list[ImageRef]] = {}
    trailing: list[ImageRef] = []
    for image in grid.images:
        if not first_row <= image.row <= last_row:
            continue
        ref = state.image(image)
        if ref is None:
            continue
        merge = grid.merge_at(image.row, image.col)
        anchor = (merge[0], merge[1]) if merge else (image.row, image.col)
        if min_col <= anchor[1] <= max_col and first_row <= anchor[0] <= last_row:
            cell_images.setdefault(anchor, []).append(ref)
        else:
            trailing.append(ref)

    table_rows: list[tuple[TableCell, ...]] = []
    for row in numbers:
        cells = []
        col = min_col
        while col <= max_col:
            merge = grid.merge_at(row, col)
            if merge and (merge[0], merge[1]) != (row, col):
                col = merge[3] + 1 if merge[0] == row else col + 1
                if merge[0] < first_row:
                    state.issue(ERROR, "MERGE_CROSSES_TABLE", "合并单元格跨越了表格边界", merge[0], merge[1])
                continue
            col_span = row_span = 1
            if merge:
                if merge[1] < min_col or merge[3] > max_col:
                    state.issue(ERROR, "MERGE_CROSSES_TABLE", "合并单元格超出表格列范围", row, col)
                if merge[2] > last_row:
                    state.issue(ERROR, "MERGE_CROSSES_TABLE", "合并单元格跨越了表格边界", row, col)
                col_span = min(merge[3], max_col) - col + 1
                row_span = min(merge[2], last_row) - row + 1
            cells.append(
                TableCell(
                    grid.text(row, col),
                    col - min_col,
                    col_span,
                    row_span,
                    tuple(cell_images.get((row, col), ())),
                )
            )
            col += col_span
        table_rows.append(tuple(cells))
    widths = _column_weights(grid, numbers, min_col, max_col)
    state.items.append(Table(widths, tuple(table_rows), header_rows, f"{grid.name}!{coord(first_row, min_col)}"))
    state.items.extend(Image(ref, f"{grid.name}!{coord(first_row, min_col)}") for ref in trailing)


def _parse_formats(state: _SheetState, raw: str, row: int) -> list[str]:
    kinds: list[str] = []
    for name in (part.strip() for part in raw.replace("＋", "+").split("+")):
        kind = FORMATS.get(name)
        if kind is None:
            state.issue(
                ERROR,
                "FORMAT_UNKNOWN",
                f"格式「{name}」无法识别，可选：{'、'.join(k for k in FORMATS if k)}",
                row,
                FORMAT_COLUMN,
            )
            kind = "paragraph"
        kinds.append(kind)
    if len(kinds) > 1 and any(kind in TABLE_KINDS for kind in kinds):
        state.issue(ERROR, "FORMAT_UNKNOWN", "表头、表格不能和其他格式用 + 组合", row, FORMAT_COLUMN)
        kinds = ["paragraph"]
    return kinds


def _row_segments(state: _SheetState, row: int, kinds: list[str], values: list[str]) -> list[tuple[str, str]]:
    if not values:
        return []
    if len(kinds) == 1:
        return [(kinds[0], _join(values))]
    if len(values) < len(kinds):
        state.issue(
            WARNING,
            "FORMAT_COUNT_EXCEEDS_CELLS",
            f"格式写了 {len(kinds)} 项，但该行只有 {len(values)} 个内容单元格，多出的格式已忽略",
            row,
            FORMAT_COLUMN,
        )
        kinds = kinds[: len(values)]
    segments = [(kind, values[index]) for index, kind in enumerate(kinds[:-1])]
    segments.append((kinds[-1], "；".join(values[len(kinds) - 1 :])))
    return segments


def _emit(state: _SheetState, kind: str, text: str, src: str, row: int) -> None:
    if kind == "image":
        return
    if kind in LIST_KINDS:
        if state.list_style != kind:
            state.flush_list()
            state.list_style = kind
            state.list_src = src
            state.list_continues = state.interrupted_list == kind
        state.list_items.append(ListItem(text, 0, src))
        state.interrupted_list = None
    elif kind == "sublist":
        if state.list_style is None:
            state.issue(ERROR, "SUBLIST_WITHOUT_LIST", "子列表前面没有列表行", row, FORMAT_COLUMN)
            state.items.append(Paragraph(text, "body", src))
        else:
            state.list_items.append(ListItem(text, 1, src))
    elif kind == "indent":
        if state.list_style:
            state.interrupted_list = state.list_style
            state.flush_list()
        state.items.append(Paragraph(text, "indent", src))
    else:
        state.flush_list()
        state.interrupted_list = None
        if kind == "h4":
            if not state.has_level3:
                state.issue(ERROR, "HEADING_LEVEL_SKIPPED", "四级标题前面没有三级标题（A 列）", row, FORMAT_COLUMN)
            if "\n" in text:
                state.issue(WARNING, "HEADING_MULTILINE", "标题包含换行，已合并为一行", row, FORMAT_COLUMN)
            state.items.append(Heading(4, " ".join(text.split()), src))
        else:
            state.items.append(Paragraph(text, "note" if kind == "note" else "body", src))


def _has_format_markers(grid: SheetGrid) -> bool:
    if grid.text(1, FORMAT_COLUMN) == HEADER_LABEL:
        return True
    return any(col == FORMAT_COLUMN and text for (_, col), text in grid.cells.items())


def _interpret_sheet(grid: SheetGrid, store_image: ImageStore, issues: list[Issue]) -> Chapter:
    state = _SheetState(grid, store_image, issues)
    images_by_row: dict[int, list[SheetImage]] = {}
    for image in grid.images:
        images_by_row.setdefault(image.row, []).append(image)

    start_row = 2 if grid.text(1, FORMAT_COLUMN) == HEADER_LABEL else 1
    for row in range(start_row, grid.max_row + 1):
        heading = "" if grid.is_covered(row, HEADING_COLUMN) else grid.text(row, HEADING_COLUMN)
        raw_format = grid.anchor_text(row, FORMAT_COLUMN)
        kinds = _parse_formats(state, raw_format, row)
        kind = kinds[0]
        values = [] if kind in TABLE_KINDS else _row_content(grid, row)
        if heading and raw_format and not values and kind not in TABLE_KINDS:
            values, heading = [heading], ""

        if heading:
            state.flush_list()
            _flush_table(state)
            if "\n" in heading:
                state.issue(WARNING, "HEADING_MULTILINE", "标题包含换行，已合并为一行", row, HEADING_COLUMN)
            heading = " ".join(heading.split())
            if len(heading) > MAX_HEADING_CHARS or heading.endswith(("。", "；", ";")):
                state.issue(
                    WARNING,
                    "HEADING_LOOKS_LIKE_TEXT",
                    f"A 列标题有 {len(heading)} 个字，更像正文；正文请填在 B 列，A 列只填三级标题",
                    row,
                    HEADING_COLUMN,
                )
            state.items.append(Heading(3, heading, f"{grid.name}!{coord(row, HEADING_COLUMN)}"))
            state.has_level3 = True
            state.interrupted_list = None

        if kind in TABLE_KINDS:
            state.flush_list()
            if kind == "table_header" and any(existing == "table" for _, existing in state.table_rows):
                _flush_table(state)
            state.table_rows.append((row, kind))
            continue
        _flush_table(state)

        row_images = images_by_row.get(row, [])
        if not values and not row_images:
            inside_merge = any(grid.is_covered(row, col) for col in CONTENT_COLUMNS)
            if raw_format and not inside_merge:
                state.issue(WARNING, "EMPTY_FORMATTED_ROW", "该行设置了格式但没有内容", row, FORMAT_COLUMN)
            continue
        src = f"{grid.name}!{coord(row, CONTENT_COLUMNS[0])}"
        for segment_kind, text in _row_segments(state, row, kinds, values):
            if text:
                _emit(state, segment_kind, text, src, row)
        if row_images:
            if state.list_style:
                state.interrupted_list = state.list_style
                state.flush_list()
            for image in row_images:
                ref = state.image(image)
                if ref is not None:
                    state.items.append(Image(ref, f"{grid.name}!{image.coord}"))
    state.flush_list()
    _flush_table(state)
    if not state.items:
        issues.append(Issue(WARNING, "EMPTY_SHEET", "工作表没有内容，只会生成章节标题", grid.name, "A1"))
    title = HEADING_PREFIX.sub("", grid.name).strip() or grid.name.strip()
    return Chapter(title, grid.name, tuple(state.items))


def normalize_lists(document: DocumentModel) -> DocumentModel:
    """Section-scoped list continuation (unified with boost-v2)."""
    chapters = []
    for chapter in document.chapters:
        seen: set[str] = set()
        items = []
        for item in chapter.items:
            if isinstance(item, Heading):
                seen.clear()
            elif isinstance(item, ListBlock):
                item = replace(item, continues=item.style in seen)
                seen.add(item.style)
                if item.style == "decimal":
                    seen.discard("letter")
                    seen.discard("circle")
            elif isinstance(item, Paragraph) and item.kind == "indent" and not seen:
                item = replace(item, kind="body")
            items.append(item)
        chapters.append(replace(chapter, items=tuple(items)))
    return replace(document, chapters=tuple(chapters))


def _read_home_table(
    grid: SheetGrid,
    start: int,
    end: int,
    columns: list[int],
    widths: tuple[float, ...],
    issues: list[Issue],
) -> Table:
    rows: list[tuple[TableCell, ...]] = []
    marker_row: int | None = None
    for row in range(start, end + 1):
        values = [grid.text(row, col) for col in columns]
        if "以下空白" in values:
            marker_row = row
            continue
        if any(values) or row == start:
            if marker_row is not None:
                issues.append(
                    Issue(
                        ERROR,
                        "CONTENT_AFTER_BLANK_MARKER",
                        "以下空白之后仍有数据，请将标记移至数据末尾",
                        grid.name,
                        coord(row, columns[0]),
                    )
                )
            rows.append(tuple(TableCell(v, idx) for idx, v in enumerate(values)))
    if marker_row is not None:
        rows.append((TableCell("以下空白", 0, len(columns)),))
    return Table(widths, tuple(rows), 1, f"{grid.name}!{coord(start, columns[0])}")


def parse_workbook(
    path: Path,
    image_dir: Path,
    *,
    max_image_bytes: int = 30 * 1024 * 1024,
    max_image_pixels: int = 100_000_000,
    max_images: int = 150,
    revision_sheet: str = "版本修改记录",
    ignored_sheets: tuple[str, ...] = ("填写说明", "首页"),
    product_label: str = "测试方案",
) -> ParseResult:
    try:
        grids, issues = read_workbook(path)
    except WorkbookError as exc:
        return ParseResult(None, (Issue(ERROR, exc.code, str(exc)),))
    issues = list(issues)
    by_name = {g.name: g for g in grids}
    book = load_workbook(path, data_only=False)

    def named(key: str):
        defined = book.defined_names.get("sop_" + key)
        if defined is None:
            issues.append(
                Issue(ERROR, "MISSING_NAMED_RANGE", f"缺少命名区域 sop_{key}，请使用标准模板")
            )
            return None
        try:
            destinations = list(defined.destinations)
            if len(destinations) != 1:
                raise ValueError()
            sheet, area = destinations[0]
            bounds = range_boundaries(area)
            if sheet not in by_name or any(v is None for v in bounds):
                raise ValueError()
            return by_name[sheet], bounds
        except (ValueError, TypeError, KeyError, AttributeError):
            issues.append(
                Issue(ERROR, "INVALID_NAMED_RANGE", f"命名区域 sop_{key} 无效，请恢复标准模板绑定")
            )
            return None

    version = named("template_version")
    if version is None or version[0].text(version[1][1], version[1][0]) != PARSER_VERSION:
        book.close()
        return ParseResult(
            None,
            (
                Issue(
                    ERROR,
                    "UNSUPPORTED_TEMPLATE",
                    f"请下载{product_label}标准模板，原始未标注表格无法可靠识别标题、列表与表格",
                ),
            ),
        )

    fields: dict[str, dict[str, str]] = {}
    for key in FIELDS:
        found = named(key)
        if found is None:
            continue
        grid, (c, r, _, _) = found
        value = grid.text(r, c)
        if key == "scope_text":
            value = re.sub(r"^\s*1[.、]?\s*适用范围\s*", "", value).strip()
        if key == "archive_month" and value:
            match = re.fullmatch(r"(\d{4})[-年/](\d{1,2})(?:月|(?:-\d{1,2}).*)?", value)
            if match:
                value = f"{match[1]}-{int(match[2]):02d}"
        fields[key] = {"value": value, "source": f"{grid.name}!{coord(r, c)}"}

    extra: dict = {"fields": fields, "references": []}
    references = named("references")
    if references:
        grid, (c, r, _, _) = references
        value = re.sub(r"^\s*2[.、]?\s*参考文献\s*", "", grid.text(r, c))
        extra["references"] = [line.strip() for line in value.splitlines() if line.strip()]

    env_area = named("environment")
    if env_area:
        grid, (c1, r1, _c2, r2) = env_area
        extra["environment"] = _item_to_dict(
            _read_home_table(grid, r1, r2, [c1, c1 + 2, c1 + 4, c1 + 6], (1, 1, 1, 1), issues)
        )
    inst_area = named("instruments")
    if inst_area:
        grid, (c1, r1, _c2, r2) = inst_area
        extra["instruments"] = _item_to_dict(
            _read_home_table(grid, r1, r2, [c1, c1 + 1, c1 + 4, c1 + 7], (1, 3, 4, 1), issues)
        )

    ignored = set(ignored_sheets)
    for key in ("home", "template_version"):
        found = named(key)
        if found:
            ignored.add(found[0].name)

    for sheet in book:
        if sheet.title in ignored:
            continue
        for row in sheet:
            for cell in row[:9]:
                if cell.data_type == "f" and not by_name[sheet.title].text(cell.row, cell.column):
                    issues.append(
                        Issue(
                            ERROR,
                            "FORMULA_NOT_CALCULATED",
                            "公式没有已计算的值，请在 Excel 中重新计算并保存后上传",
                            sheet.title,
                            cell.coordinate,
                        )
                    )
    book.close()

    image_count = 0

    def store_image(image: SheetImage) -> ImageRef:
        nonlocal image_count
        image_count += 1
        if image_count > max_images:
            raise WorkbookError("TOO_MANY_IMAGES", "正文图片数量超过限制")
        processed = process_image(
            image.data, max_bytes=max_image_bytes, max_pixels=max_image_pixels
        )
        image_dir.mkdir(parents=True, exist_ok=True)
        target = image_dir / f"{image_count:03d}{processed.output_extension}"
        target.write_bytes(processed.data)
        return ImageRef(
            f"img{image_count:03d}",
            str(target.resolve()),
            processed.sha256,
            image.display_w or processed.processed_width,
            image.display_h or processed.processed_height,
        )

    chapters: list[Chapter] = []
    revisions: list[str] = []
    chapter_grids: list[SheetGrid] = []
    try:
        for grid in grids:
            name = grid.name.strip()
            if name in ignored:
                continue
            if grid.hidden:
                issues.append(Issue(WARNING, "SHEET_HIDDEN", "隐藏的工作表不会生成", grid.name, "A1"))
                continue
            if name == revision_sheet:
                for row in range(1, grid.max_row + 1):
                    vals = [
                        grid.text(row, col)
                        for col in range(1, FORMAT_COLUMN + 1)
                        if not grid.is_covered(row, col) and grid.text(row, col)
                    ]
                    if vals:
                        revisions.append("".join(vals) if len(vals) == 1 else "，".join(vals))
                continue
            if not any(grid.cells.values()) and not grid.images:
                continue
            chapter_grids.append(grid)
            chapters.append(_interpret_sheet(grid, store_image, issues))
    except (ValueError, WorkbookError) as exc:
        issues.append(Issue(ERROR, getattr(exc, "code", "INVALID_WORKBOOK"), str(exc)))

    if not chapters:
        issues.append(Issue(ERROR, "NO_CHAPTERS", "工作簿中没有可生成的章节工作表"))
    elif not any(_has_format_markers(g) for g in chapter_grids):
        issues.append(
            Issue(
                ERROR,
                "NO_FORMAT_COLUMN",
                "未检测到「格式」列（J 列），请使用标准模板填写 J 列格式后重新上传",
            )
        )
    if not revisions:
        issues.append(
            Issue(WARNING, "EMPTY_REVISION_HISTORY", "「版本修改记录」工作表为空，第 6 章将不含记录行", revision_sheet, "A1")
        )

    document = normalize_lists(
        DocumentModel(
            tuple(chapters),
            tuple(revisions),
            parser_version=PARSER_VERSION,
            extra=extra,
        )
    )
    return ParseResult(document, tuple(issues))
