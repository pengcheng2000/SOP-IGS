import { ArrowRightOutlined, CloudUploadOutlined, DownloadOutlined, FileExcelOutlined, FileTextOutlined } from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { App as AntApp, Button, Card, Collapse, Descriptions, Progress, Skeleton, Space, Tag, Typography, Upload } from "antd";
import { useState } from "react";
import { api, uploadWithProgress } from "../../api";
import SourceIssueList from "../../components/SourceIssueList";
import { formatLocalDateTime } from "../../time";
import type { BoostConfig, BoostProject, SourceFile } from "./types";
import SourcePreview, { PreviewItem } from "./SourcePreview";

const { Title, Text } = Typography;

export default function SourceFileStep({
  project,
  config,
  onChanged,
  onNext,
  nextLabel = "下一步：信息确认",
}: {
  project: BoostProject;
  config: BoostConfig;
  onChanged: (source: SourceFile) => void;
  onNext?: () => void;
  nextLabel?: string;
}) {
  const { message } = AntApp.useApp();
  const queryClient = useQueryClient();
  const [progress, setProgress] = useState<{ percent: number; stage: "uploading" | "processing" }>();
  const source = useQuery({
    queryKey: ["boost-source-file", project.id],
    queryFn: () => api<SourceFile | null>(`/api/boost/projects/${project.id}/source-file`)
  });

  async function upload(file: File) {
    const body = new FormData();
    body.append("file", file);
    setProgress({ percent: 0, stage: "uploading" });
    try {
      const result = await uploadWithProgress<SourceFile>(`/api/boost/projects/${project.id}/source-file`, body, (percent, stage) => setProgress({ percent, stage }));
      queryClient.setQueryData(["boost-source-file", project.id], result);
      queryClient.invalidateQueries({ queryKey: ["boost-preflight", project.id] });
      onChanged(result);
      if (result.status === "parsed") message.success(result.warning_count ? `解析完成，有 ${result.warning_count} 条提醒` : "解析完成");
      else message.error(`分类表有 ${result.error_count} 个错误，请修正后重新上传`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "上传失败");
    } finally {
      setProgress(undefined);
    }
  }

  const current = source.data;
  return (
    <Card className="workspace-card" bordered={false}>
      <div className="section-heading">
        <div><Title level={3}>测试项分类表</Title><Text type="secondary">首页填写基础信息与第1～4章内容；测试工作表生成 5.x 章节。修改信息请编辑 Excel 后重新上传。</Text></div>
      </div>
      {config.input_template_available && (
        <div className="template-banner">
          <div className="template-banner-text">
            <FileTextOutlined className="template-banner-icon" />
            <div>
              <h4>请先下载标准模板，按模板里的「填写说明」填写后再上传</h4>
              <p>没有「格式」列的旧版表格无法识别标题、列表和表格，会被拒绝上传。模板已包含完整的章节结构，只需要修改内容即可。</p>
            </div>
          </div>
          <Button type="primary" size="large" icon={<DownloadOutlined />} href="/api/boost/input-template">下载标准模板</Button>
        </div>
      )}
      <Upload.Dragger
        accept=".xlsx"
        showUploadList={false}
        disabled={Boolean(progress)}
        beforeUpload={(file) => { void upload(file); return false; }}
      >
        <p className="ant-upload-drag-icon"><CloudUploadOutlined /></p>
        <p className="ant-upload-text">{current ? "拖入新的分类表以替换当前版本" : "拖入或点击上传测试项分类表（.xlsx）"}</p>
        <p className="ant-upload-hint">请上传按标准模板填写的 .xlsx；上传后立即解析，问题会定位到具体工作表和单元格。</p>
      </Upload.Dragger>
      {progress && <Progress percent={progress.stage === "processing" ? 100 : progress.percent} status="active" format={() => (progress.stage === "processing" ? "解析中" : `${progress.percent}%`)} />}
      {source.isLoading ? <Skeleton active /> : current && (
        <div className="source-current">
          <Descriptions
            size="small"
            column={{ xs: 1, md: 3 }}
            items={[
              { key: "file", label: "文件", children: <Space><FileExcelOutlined /><a href={`/api/boost/source-files/${current.id}/original`}>{current.original_filename}</a></Space> },
              { key: "time", label: "上传时间", children: formatLocalDateTime(current.created_at ?? undefined) },
              { key: "status", label: "状态", children: current.status === "parsed" ? <Tag color="success">可生成</Tag> : <Tag color="error">有错误</Tag> },
              { key: "chapters", label: "章节", children: current.chapter_count ?? 0 },
              { key: "tables", label: "表格", children: current.table_count ?? 0 },
              { key: "images", label: "图片", children: current.image_count ?? 0 }
            ]}
          />
          <SourceIssueList issues={current.issues} templateHref={config.input_template_available ? "/api/boost/input-template" : undefined} />
          {current.status === "parsed" && onNext && (
            <div className="step-next-bar">
              <Text>Excel 已解析完成，可预览下方章节内容或直接进入下一步。</Text>
              <Button type="primary" onClick={onNext}>
                {nextLabel} <ArrowRightOutlined />
              </Button>
            </div>
          )}
          {current.document?.extra?.fields && (
            <Collapse
              style={{ marginTop: 18 }}
              items={[
                {
                  key: "home",
                  label: "首页内容（1–4章）",
                  children: (
                    <>
                      {current.document.extra.fields.scope_text?.value && <p>{current.document.extra.fields.scope_text.value}</p>}
                      {current.document.extra.references?.map((line, i) => <p key={i}>{line}</p>)}
                      {current.document.extra.environment && <PreviewItem item={current.document.extra.environment} />}
                      {current.document.extra.instruments && <PreviewItem item={current.document.extra.instruments} />}
                    </>
                  ),
                },
              ]}
            />
          )}
          {current.document && <SourcePreview document={current.document} />}
        </div>
      )}
    </Card>
  );
}
