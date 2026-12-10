from ...cabinet_plan.docx.pagination import keep_headings_with_content
from ...document_common.word import finalize_document


def _adjust_if_home_fits(document):
    # If page 1 (home) or page 2 (summary) already overflowed, skip moving headings:
    # validate_pagination will reject the run as PAGE_LAYOUT_OVERFLOW, and inserting
    # manual page breaks across an overflowed tall first-page footer can stall Word.
    summary_page = int(document.Bookmarks.Item("PlanSummary").Range.Information(3))
    body_page = int(document.Bookmarks.Item("PlanBody").Range.Information(3))
    if summary_page != 2 or body_page != 3:
        return {"orphan_headings": 0, "headings_moved_to_next_page": 0, "skipped_due_to_overflow": True}
    return keep_headings_with_content(document)


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    sys.stdout.reconfigure(encoding="utf-8")
    report = finalize_document(
        Path(sys.argv[1]),
        bookmarks=("PlanSummary", "PlanBody", "PlanTitleBlock"),
        pdf_path=Path(sys.argv[2]) if len(sys.argv) > 2 else None,
        layout_adjuster=_adjust_if_home_fits,
    )
    report["title_block_page"] = report["bookmark_pages"].pop("PlanTitleBlock")
    print(json.dumps(report, ensure_ascii=False))
