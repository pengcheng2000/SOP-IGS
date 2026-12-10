import { ArrowLeftOutlined, ArrowRightOutlined, CloudUploadOutlined, DownloadOutlined, FileExcelOutlined, FileTextOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Card, Col, Collapse, DatePicker, Descriptions, Form, Input, Progress, Row, Segmented, Skeleton, Space, Tag, Typography, Upload } from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { api, uploadWithProgress } from "../../api";
import ProjectDeleteButton from "../../components/ProjectDeleteButton";
import SourceIssueList from "../../components/SourceIssueList";
import { BUSINESSES, type ProductPlanKind } from "../../projectKinds";
import { formatLocalDateTime } from "../../time";
import BoostGenerationPanel from "../boost/BoostGenerationPanel";
import SourcePreview, { PreviewItem } from "../boost/SourcePreview";
import type { SourceFile } from "../boost/types";
import "../boost/boost.css";
import type { ProductPlanConfig, ProductPlanDocument, ProductPlanProject } from "./types";

const { Title, Text, Paragraph } = Typography;

function apiBase(kind: ProductPlanKind): string {
  return `/api/product-plans/${kind}`;
}

function productMeta(kind: ProductPlanKind) {
  const entry = BUSINESSES.find((item) => item.value === kind)!;
  return {
    label: entry.label,
    tagColor: kind === "aio" ? "geekblue" : "volcano",
  };
}

export function useProductPlanConfig(kind: ProductPlanKind) {
  return useQuery({
    queryKey: ["product-plan-config", kind],
    queryFn: () => api<ProductPlanConfig>(`${apiBase(kind)}/config`),
    staleTime: 60_000,
  });
}

export function ProductPlanCard({
  project,
  onOpen,
  onDeleted,
}: {
  project: ProductPlanProject;
  onOpen: (p: ProductPlanProject) => void;
  onDeleted: () => void;
}) {
  const meta = productMeta(project.product_kind);
  return (
    <Card
      className="project-card"
      hoverable
      onClick={() => onOpen(project)}
      actions={[
        <ProjectDeleteButton
          key="delete"
          name={project.name}
          path={`${apiBase(project.product_kind)}/projects/${project.id}`}
          onDeleted={onDeleted}
        />,
      ]}
    >
      <div className="project-card-head">
        <div className="project-icon">
          <FileExcelOutlined />
        </div>
        <Space size={4}>
          <Tag color={meta.tagColor}>{meta.label}</Tag>
          <Tag color="cyan">测试方案</Tag>
        </Space>
      </div>
      <Title level={4} className="project-card-title">{project.name}</Title>
      <Paragraph className="project-card-desc" ellipsis={{ rows: 2 }}>
        {project.description || `编辑 ${meta.label} 测试项分类表，一键生成测试方案`}
      </Paragraph>
      <div className="project-card-footer">
        <div className="project-stats">
          <span>
            <b>{project.source_file?.chapter_count ?? 0}</b> 章节
          </span>
          <span>
            <b>{project.source_file?.image_count ?? 0}</b> 图片
          </span>
          <span>
            {project.source_file
              ? project.source_file.status === "parsed"
                ? "已解析"
                : "需修正 Excel"
              : "待上传 Excel"}
          </span>
        </div>
        <div className="project-updated">更新于 {formatLocalDateTime(project.updated_at)}</div>
      </div>
    </Card>
  );
}

function Information({
  project,
  config,
  onSaved,
  onGoSource,
  onNext,
}: {
  project: ProductPlanProject;
  config: ProductPlanConfig;
  onSaved: () => void;
  onGoSource: () => void;
  onNext: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const imported = config.fields.filter((f) => project.field_sources[f.key]?.kind === "excel");
  const missing = config.fields.filter((f) => project.field_sources[f.key]?.kind !== "excel");
  useEffect(() => {
    form.resetFields();
    form.setFieldsValue({ name: project.name, description: project.description, ...project.fields });
  }, [project, form]);
  const save = useMutation({
    mutationFn: (values: Record<string, string>) =>
      api(`${apiBase(project.product_kind)}/projects/${project.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          revision: project.revision,
          ...(values.name !== project.name ? { name: values.name } : {}),
          description: values.description || "",
          fields: Object.fromEntries(missing.map((f) => [f.key, values[f.key] || ""])),
        }),
      }),
    onSuccess: () => {
      message.success("补充信息已保存");
      onSaved();
    },
    onError: (error) => message.error(error.message),
  });
  return (
    <Card className="workspace-card" bordered={false}>
      <div className="section-heading">
        <div>
          <Title level={3}>信息确认</Title>
          <Text type="secondary">
            Excel 已填写的信息直接使用；缺失项（如签署人、电子文件名等）可在此补充，已填项需在 Excel 中修改后重传。
          </Text>
        </div>
        <Tag color="green">只补缺项</Tag>
      </div>
      {!project.source_file && (
        <Alert
          type="info"
          showIcon
          message="请先上传测试项分类表，系统将自动读取已有信息。"
          action={
            <Button size="small" type="link" onClick={onGoSource}>
              前往上传 <ArrowRightOutlined />
            </Button>
          }
        />
      )}
      {project.source_file && (
        <>
          <Descriptions
            title="已从 Excel 读取"
            column={{ xs: 1, md: 2 }}
            styles={{ label: { whiteSpace: "nowrap", width: 100 } }}
            bordered
            size="small"
            items={imported.map((f) => ({
              key: f.key,
              label: f.label,
              span: f.multiline || f.key === "document_title" ? { xs: 1, md: 2 } : 1,
              children: (
                <>
                  <div style={{ whiteSpace: "pre-wrap" }}>{project.resolved_fields[f.key]}</div>
                  <Text type="secondary">{project.field_sources[f.key]?.cell}</Text>
                </>
              ),
            }))}
          />
          <Form
            form={form}
            layout="vertical"
            onFinish={(values) => save.mutate(values)}
            style={{ marginTop: 24 }}
          >
            <Row gutter={18}>
              <Col xs={24} md={12}>
                <Form.Item name="name" label="列表显示名称" rules={[{ required: true }]}>
                  <Input />
                </Form.Item>
              </Col>
              <Col xs={24} md={12}>
                <Form.Item name="description" label="项目说明（可选）">
                  <Input />
                </Form.Item>
              </Col>
            </Row>
            <Title level={5}>Excel 缺少的信息</Title>
            <Row gutter={18}>
              {missing.map((f) => (
                <Col xs={24} md={f.multiline ? 24 : 12} key={f.key}>
                  {f.type === "month" ? (
                    <Form.Item
                      name={f.key}
                      label={f.label}
                      rules={f.required ? [{ required: true, message: `请补充${f.label}` }] : undefined}
                      getValueProps={(value?: string) => ({ value: value ? dayjs(`${value}-01`) : null })}
                      normalize={(value: dayjs.Dayjs | null) => value?.format("YYYY-MM") || ""}
                    >
                      <DatePicker picker="month" format="YYYY-MM" style={{ width: "100%" }} />
                    </Form.Item>
                  ) : (
                    <Form.Item
                      name={f.key}
                      label={`${f.label}${f.required ? "" : "（可选）"}`}
                      rules={f.required ? [{ required: true, message: `请补充${f.label}` }] : undefined}
                    >
                      {f.multiline ? (
                        <Input.TextArea rows={3} placeholder={f.placeholder} />
                      ) : (
                        <Input placeholder={f.placeholder} />
                      )}
                    </Form.Item>
                  )}
                </Col>
              ))}
            </Row>
            {!missing.length && <Text type="success">文档所需信息已全部在 Excel 中填写。</Text>}
            <div className="step-form-actions">
              <Button type="primary" htmlType="submit" loading={save.isPending}>
                保存补充信息
              </Button>
              <Button onClick={onNext}>
                前往生成方案 <ArrowRightOutlined />
              </Button>
            </div>
          </Form>
        </>
      )}
    </Card>
  );
}

function SourceStep({
  project,
  onChanged,
  onNext,
}: {
  project: ProductPlanProject;
  onChanged: () => void;
  onNext: () => void;
}) {
  const { message } = App.useApp();
  const cache = useQueryClient();
  const base = apiBase(project.product_kind);
  const meta = productMeta(project.product_kind);
  const [progress, setProgress] = useState<{ percent: number; stage: string }>();
  const source = useQuery({
    queryKey: ["product-plan-source", project.product_kind, project.id],
    queryFn: () =>
      api<(SourceFile & { document: ProductPlanDocument | null }) | null>(
        `${base}/projects/${project.id}/source-file`
      ),
  });

  async function upload(file: File) {
    const body = new FormData();
    body.append("file", file);
    setProgress({ percent: 0, stage: "uploading" });
    try {
      const result = await uploadWithProgress<SourceFile>(
        `${base}/projects/${project.id}/source-file`,
        body,
        (percent, stage) => setProgress({ percent, stage })
      );
      cache.setQueryData(["product-plan-source", project.product_kind, project.id], result);
      onChanged();
      if (result.status === "parsed") message.success("解析完成，请确认信息后生成方案");
      else message.error("Excel 有错误，请按提示修正后重新上传");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "上传失败");
    } finally {
      setProgress(undefined);
    }
  }

  const current = source.data;
  const document = current?.document;
  return (
    <Card className="workspace-card" bordered={false}>
      <div className="section-heading">
        <div>
          <Title level={3}>上传测试项分类表</Title>
          <Text type="secondary">
            使用 {meta.label} 标准模板，在 Excel 中编辑并按需增删章节，上传后预览结构并检查信息。
          </Text>
        </div>
      </div>
      <div className="template-banner">
        <div className="template-banner-text">
          <FileTextOutlined className="template-banner-icon" />
          <div>
            <h4>{meta.label}测试方案标准模板</h4>
            <p>
              首页填写基础信息与电子文件名，每张测试工作表对应一个 5.x 章节（A 列三级标题，B–I 列内容/表格，J 列格式），版本修改记录直接读取自对应工作表。
            </p>
          </div>
        </div>
        <Button type="primary" icon={<DownloadOutlined />} href={`${base}/input-template`}>
          下载标准模板
        </Button>
      </div>
      <Upload.Dragger
        accept=".xlsx"
        showUploadList={false}
        disabled={Boolean(progress)}
        beforeUpload={(file) => {
          void upload(file);
          return false;
        }}
      >
        <p className="ant-upload-drag-icon">
          <CloudUploadOutlined />
        </p>
        <p className="ant-upload-text">
          {current ? "上传新的 Excel，替换当前输入版本" : "拖入或点击上传测试项分类表 Excel"}
        </p>
        <p className="ant-upload-hint">
          A 列三级标题，B–I 列正文与表格，J 列格式；Excel 中缺失的字段可在下一步网页补填。
        </p>
      </Upload.Dragger>
      {progress && (
        <Progress
          percent={progress.stage === "processing" ? 100 : progress.percent}
          status="active"
          format={() => (progress.stage === "processing" ? "解析中" : `${progress.percent}%`)}
        />
      )}
      {source.isLoading ? (
        <Skeleton active />
      ) : (
        current && (
          <div className="source-current">
            <Space wrap>
              <a href={`${base}/source-files/${current.id}/original`}>{current.original_filename}</a>
              <Tag color={current.status === "parsed" ? "green" : "red"}>
                {current.status === "parsed" ? "解析完成" : "需要修正"}
              </Tag>
              <Text>
                {current.chapter_count || 0} 个测试章节 · {current.image_count || 0} 张图片
              </Text>
            </Space>
            <SourceIssueList issues={current.issues} templateHref={`${base}/input-template`} />
            {current.status === "parsed" && (
              <div className="step-next-bar">
                <Text>Excel 已解析完成，可预览下方章节内容或直接进入下一步确认信息。</Text>
                <Button type="primary" onClick={onNext}>
                  下一步：信息确认 <ArrowRightOutlined />
                </Button>
              </div>
            )}
            {document && (
              <>
                <Collapse
                  style={{ marginTop: 18 }}
                  items={[
                    {
                      key: "home",
                      label: "首页内容（1–4章）",
                      children: (
                        <>
                          <p>{document.extra.fields.scope_text?.value}</p>
                          {document.extra.references.map((s, i) => (
                            <p key={i}>{s}</p>
                          ))}
                          {document.extra.environment && <PreviewItem item={document.extra.environment} />}
                          {document.extra.instruments && <PreviewItem item={document.extra.instruments} />}
                        </>
                      ),
                    },
                  ]}
                />
                <SourcePreview document={document} startNumber={1} showRevisions={false} />
                <Collapse
                  style={{ marginTop: 12 }}
                  items={[
                    {
                      key: "version",
                      label: "6. 版本修改记录",
                      children: document.revision_history.length ? (
                        document.revision_history.map((line, idx) => <p key={idx}>{line}</p>)
                      ) : (
                        <Text type="secondary">「版本修改记录」工作表为空</Text>
                      ),
                    },
                  ]}
                />
              </>
            )}
          </div>
        )
      )}
      {source.isError && <Alert type="error" message={source.error.message} />}
    </Card>
  );
}

export default function ProductPlanWorkspace({
  initial,
  onBack,
  isAdmin,
  initialStep,
  onStepChange,
}: {
  initial: ProductPlanProject;
  onBack: () => void;
  isAdmin: boolean;
  initialStep?: string;
  onStepChange?: (step: string) => void;
}) {
  const validSteps = ["source", "info", "generate"];
  const [step, setStepState] = useState(initialStep && validSteps.includes(initialStep) ? initialStep : "source");
  useEffect(() => {
    if (initialStep && validSteps.includes(initialStep) && initialStep !== step) setStepState(initialStep);
  }, [initialStep]);
  function setStep(next: string) {
    setStepState(next);
    onStepChange?.(next);
  }
  const cache = useQueryClient();
  const kind = initial.product_kind;
  const base = apiBase(kind);
  const meta = productMeta(kind);
  const config = useProductPlanConfig(kind);
  const projectQuery = useQuery({
    queryKey: ["product-plan-project", kind, initial.id],
    queryFn: () => api<ProductPlanProject>(`${base}/projects/${initial.id}`),
    initialData: initial,
  });
  const project = projectQuery.data;

  function refresh() {
    cache.invalidateQueries({ queryKey: ["product-plan-project", kind, initial.id] });
    cache.invalidateQueries({ queryKey: ["product-plan-projects", kind] });
    cache.invalidateQueries({ queryKey: [`product-plan-${kind}-preflight`, initial.id] });
  }

  return (
    <main className="workspace-shell">
      <div className="workspace-top">
        <div className="workspace-top-left">
          <Button className="workspace-top-back" type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
            返回项目列表
          </Button>
          <div>
            <Text className="eyebrow">{meta.label} · 测试方案</Text>
            <Title level={2}>{project.name}</Title>
          </div>
        </div>
        <Tag color={meta.tagColor}>{meta.label}</Tag>
      </div>
      <Segmented
        className="workspace-nav"
        block
        value={step}
        onChange={(v) => setStep(String(v))}
        options={[
          { value: "source", label: "01 上传测试项分类表" },
          { value: "info", label: "02 信息确认" },
          { value: "generate", label: "03 生成方案" },
        ]}
      />
      {config.isLoading ? (
        <Skeleton active />
      ) : !config.data?.available ? (
        <Alert showIcon type="error" message={`${meta.label}测试方案模板不可用，请联系管理员`} />
      ) : (
        <>
          {step === "source" && <SourceStep project={project} onChanged={refresh} onNext={() => setStep("info")} />}
          {step === "info" && (
            <Information
              project={project}
              config={config.data}
              onSaved={refresh}
              onGoSource={() => setStep("source")}
              onNext={() => setStep("generate")}
            />
          )}
          {step === "generate" && (
            <BoostGenerationPanel
              project={project}
              isAdmin={isAdmin}
              apiBase={base}
              queryPrefix={`product-plan-${kind}`}
              sourceLabel="测试项分类表"
              onNavigateStep={(target) => setStep(target)}
            />
          )}
        </>
      )}
    </main>
  );
}
