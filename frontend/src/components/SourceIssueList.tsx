import { DownloadOutlined } from "@ant-design/icons";
import { Alert, Button, Tag } from "antd";
import type { ParseIssue } from "../features/boost/types";

export default function SourceIssueList({
  issues,
  templateHref,
}: {
  issues: ParseIssue[];
  templateHref?: string;
}) {
  if (!issues.length) return null;
  const bySheet = new Map<string, ParseIssue[]>();
  for (const issue of issues) {
    const key = issue.sheet || "工作簿";
    bySheet.set(key, [...(bySheet.get(key) ?? []), issue]);
  }
  return (
    <div className="source-issues">
      {[...bySheet.entries()].map(([sheet, entries]) => {
        const hasError = entries.some((issue) => issue.severity === "error");
        const needsTemplate =
          Boolean(templateHref) &&
          entries.some(
            (issue) => issue.code === "NO_FORMAT_COLUMN" || issue.code === "UNSUPPORTED_TEMPLATE"
          );
        return (
          <Alert
            key={sheet}
            type={hasError ? "error" : "warning"}
            showIcon
            message={`${sheet}（${entries.length} 条${hasError ? "问题" : "提醒"}）`}
            action={
              needsTemplate && templateHref ? (
                <Button type="primary" danger size="small" icon={<DownloadOutlined />} href={templateHref}>
                  下载标准模板
                </Button>
              ) : undefined
            }
            description={
              <ul>
                {entries.map((issue, index) => (
                  <li key={index}>
                    {issue.cell && (
                      <Tag color={issue.severity === "error" ? "red" : "orange"}>{issue.cell}</Tag>
                    )}
                    {issue.message}
                  </li>
                ))}
              </ul>
            }
          />
        );
      })}
    </div>
  );
}
