import { Button, Collapse, Empty, Image, Tag, Typography } from "antd";
import { useEffect, useState } from "react";
import type { SourceDocument, SourceItem, SourceTableCell } from "./types";

const { Text } = Typography;

function CellContent({ cell }: { cell: SourceTableCell }) {
  return (
    <>
      {cell.text.split("\n").map((line, index) => <div key={index}>{line}</div>)}
      {cell.images.map((image) => <Image key={image.id} src={image.url} width={Math.min(image.px_w, 220)} preview={{ mask: "预览" }} />)}
    </>
  );
}

export function PreviewItem({ item, number, listStart = 1 }: { item: SourceItem; number?: string; listStart?: number }) {
  switch (item.type) {
    case "heading":
      return <div className={`preview-heading level-${item.level}`}><span className="preview-number">{number}</span>{item.text}</div>;
    case "paragraph":
      return <p className={item.kind === "note" ? "preview-note" : "preview-paragraph"}>{item.kind === "note" && !item.text.startsWith("★") ? "★" : ""}{item.text}</p>;
    case "list": {
      const ListTag = item.style === "bullet" ? "ul" : "ol";
      return (
        <ListTag className={`preview-list ${item.style}`} start={ListTag === "ol" ? listStart : undefined}>
          {item.items.map((entry, index) => <li key={index} className={entry.level ? "sub" : undefined}>{entry.text}</li>)}
        </ListTag>
      );
    }
    case "table":
      return (
        <div className="preview-table-wrap">
          <table className="preview-table">
            <tbody>
              {item.rows.map((row, rowIndex) => (
                <tr key={rowIndex} className={rowIndex < item.header_rows ? "header" : undefined}>
                  {row.map((cell) => (
                    <td key={cell.col} colSpan={cell.col_span} rowSpan={cell.row_span}><CellContent cell={cell} /></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "image":
      return <div className="preview-image"><Image src={item.ref.url} width={Math.min(item.ref.px_w, 480)} preview={{ mask: "预览" }} /></div>;
  }
}

export function PreviewItems({ items, numbers = [] }: { items: SourceItem[]; numbers?: (string | undefined)[] }) {
  const counters: Record<string, number> = {};
  return <>{items.map((item, index) => {
    let start = 1;
    if (item.type === "list") {
      start = item.continues ? (counters[item.style] ?? 0) + 1 : 1;
      counters[item.style] = start - 1 + item.items.filter(entry => !entry.level).length;
    }
    return <PreviewItem key={index} item={item} number={numbers[index]} listStart={start} />;
  })}</>;
}

function numberItems(chapterNumber: number, items: SourceItem[]): (string | undefined)[] {
  let level3 = 0;
  let level4 = 0;
  return items.map((item) => {
    if (item.type !== "heading") return undefined;
    if (item.level === 3) {
      level3 += 1;
      level4 = 0;
      return `5.${chapterNumber}.${level3}`;
    }
    level4 += 1;
    return `5.${chapterNumber}.${level3}.${level4}`;
  });
}

export default function SourcePreview({
  document,
  startNumber = 2,
  showRevisions = true,
}: {
  document: SourceDocument;
  startNumber?: number;
  showRevisions?: boolean;
}) {
  const [activeKeys, setActiveKeys] = useState<string[]>(["0"]);
  useEffect(() => {
    setActiveKeys(document.chapters.length ? ["0"] : []);
  }, [document]);

  if (!document.chapters.length) return <Empty description="没有可生成的章节" />;
  const allKeys = document.chapters.map((_, index) => String(index));
  const allExpanded = activeKeys.length === allKeys.length;
  return (
    <div className="source-preview">
      <div className="source-preview-toolbar">
        <Text type="secondary">共 {document.chapters.length} 个测试章节</Text>
        <Button
          size="small"
          type="text"
          onClick={() => setActiveKeys(allExpanded ? [] : allKeys)}
        >
          {allExpanded ? "折叠全部章节" : "展开全部章节"}
        </Button>
      </div>
      <Collapse
        activeKey={activeKeys}
        onChange={(keys) => setActiveKeys(Array.isArray(keys) ? keys.map(String) : [String(keys)])}
        items={document.chapters.map((chapter, index) => {
          const chapterNumber = index + startNumber;
          const numbers = numberItems(chapterNumber, chapter.items);
          const tables = chapter.items.filter((item) => item.type === "table").length;
          return {
            key: String(index),
            label: <span className="preview-chapter">5.{chapterNumber} {chapter.title}</span>,
            extra: <Text type="secondary">{chapter.items.length} 项{tables ? ` · ${tables} 表` : ""}</Text>,
            children: chapter.items.length
              ? <PreviewItems items={chapter.items} numbers={numbers} />
              : <Text type="secondary">此章节没有内容，只生成标题</Text>
          };
        })}
      />
      {showRevisions && document.revision_history.length > 0 && (
        <div className="preview-revisions">
          <Tag>版本修改记录</Tag>
          {document.revision_history.map((line, index) => <div key={index}>{line}</div>)}
        </div>
      )}
    </div>
  );
}
