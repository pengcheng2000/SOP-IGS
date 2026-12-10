import { ArrowLeftOutlined, ArrowRightOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App as AntApp, Button, Card, Col, DatePicker, Descriptions, Form, Input, Row, Segmented, Skeleton, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { api } from "../../api";
import "./boost.css";
import BoostBasicInfo from "./BoostBasicInfo";
import BoostGenerationPanel from "./BoostGenerationPanel";
import SourceFileStep from "./SourceFileStep";
import type { BoostConfig, BoostProject } from "./types";

const { Title, Text } = Typography;

const LEGACY_STEPS = [
  { value: "basic", label: "01 基础信息" },
  { value: "source", label: "02 测试项分类表" },
  { value: "generate", label: "03 生成文档" }
];

const MODERN_STEPS = [
  { value: "source", label: "01 上传测试项分类表" },
  { value: "info", label: "02 信息确认" },
  { value: "generate", label: "03 生成方案" }
];

export function useBoostConfig() {
  return useQuery({ queryKey: ["boost-config"], queryFn: () => api<BoostConfig>("/api/boost/config"), staleTime: 60_000 });
}

function BoostInformation({
  project,
  config,
  onSaved,
  onGoSource,
  onNext,
}: {
  project: BoostProject;
  config: BoostConfig;
  onSaved: (updated: BoostProject) => void;
  onGoSource: () => void;
  onNext: () => void;
}) {
  const { message } = AntApp.useApp();
  const [form] = Form.useForm<Record<string, string>>();
  const activeFields = config.fields.filter((f) => !f.legacy_only && f.key !== "project_references");
  const imported = activeFields.filter((f) => project.field_sources?.[f.key]?.kind === "excel");
  const missing = activeFields.filter((f) => project.field_sources?.[f.key]?.kind !== "excel");

  useEffect(() => {
    form.resetFields();
    const fieldValues: Record<string, string> = {};
    for (const f of missing) {
      fieldValues[f.key] = project.resolved_fields?.[f.key] ?? (f.column ? project[f.column] : project.fields?.[f.key] ?? "");
    }
    form.setFieldsValue({
      name: project.name,
      description: project.description,
      ...fieldValues,
    });
  }, [project, config, form]);

  const save = useMutation({
    mutationFn: (values: Record<string, string>) => {
      const body: Record<string, unknown> = {
        revision: project.revision,
        ...(values.name !== project.name ? { name: values.name } : {}),
        description: values.description || "",
      };
      const fieldsPayload: Record<string, string> = {};
      for (const f of missing) {
        const val = (values[f.key] ?? "").trim();
        if (f.column) body[f.column] = val;
        else fieldsPayload[f.key] = val;
      }
      body.fields = fieldsPayload;
      return api<BoostProject>(`/api/boost/projects/${project.id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
    },
    onSuccess: (updated) => {
      message.success("补充信息已保存");
      onSaved(updated);
    },
    onError: (error) => message.error(error.message),
  });

  return (
    <Card className="workspace-card" bordered={false}>
      <div className="section-heading">
        <div>
          <Title level={3}>信息确认</Title>
          <Text type="secondary">
            Excel 已填写的信息直接使用；缺失项（如电子文件名、签署人、归档年月等）可在此补充，已填项需在 Excel 中修改后重传。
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
              span: f.multiline || f.key === "document_title" || f.key === "scope_text" ? { xs: 1, md: 2 } : 1,
              children: (
                <>
                  <div style={{ whiteSpace: "pre-wrap" }}>{project.resolved_fields?.[f.key]}</div>
                  <Text type="secondary">{project.field_sources?.[f.key]?.cell}</Text>
                </>
              ),
            }))}
          />
          <Form form={form} layout="vertical" onFinish={(values) => save.mutate(values)} style={{ marginTop: 24 }}>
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
                <Col xs={24} md={f.multiline || f.key === "scope_text" || f.key === "title_subject" ? 24 : 12} key={f.key}>
                  {f.type === "month" ? (
                    <Form.Item
                      name={f.key}
                      label={`${f.label}${f.required ? "" : "（可选）"}`}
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
                      {f.multiline || f.key === "scope_text" || f.key === "title_subject" ? (
                        <Input.TextArea rows={f.key === "title_subject" ? 2 : 3} placeholder={f.placeholder} />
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

export default function BoostWorkspace({
  initial,
  onBack,
  isAdmin,
  initialStep,
  onStepChange,
}: {
  initial: BoostProject;
  onBack: () => void;
  isAdmin: boolean;
  initialStep?: string;
  onStepChange?: (step: string) => void;
}) {
  const cache = useQueryClient();
  const projectQuery = useQuery({
    queryKey: ["boost-project", initial.id],
    queryFn: () => api<BoostProject>(`/api/boost/projects/${initial.id}`),
    initialData: initial,
  });
  const project = projectQuery.data;
  const isLegacy = Boolean(project.source_file && project.field_sources?.document_title?.kind === "legacy");
  const validSteps = isLegacy ? ["basic", "source", "generate"] : ["source", "info", "generate"];
  const [step, setStepState] = useState(initialStep && validSteps.includes(initialStep) ? initialStep : "source");

  useEffect(() => {
    if (initialStep && validSteps.includes(initialStep) && initialStep !== step) {
      setStepState(initialStep);
    }
  }, [initialStep, isLegacy]);

  function setStep(next: string) {
    setStepState(next);
    onStepChange?.(next);
  }

  function refresh(updated?: BoostProject) {
    if (updated) cache.setQueryData(["boost-project", initial.id], updated);
    else cache.invalidateQueries({ queryKey: ["boost-project", initial.id] });
    cache.invalidateQueries({ queryKey: ["boost-projects"] });
    cache.invalidateQueries({ queryKey: ["boost-preflight", initial.id] });
  }

  const config = useBoostConfig();
  return (
    <main className="workspace-shell boost-workspace">
      <div className="workspace-top">
        <div className="workspace-top-left">
          <Button className="workspace-top-back" type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>返回项目列表</Button>
          <div><Text className="eyebrow">升压一体机 · 测试方案</Text><Title level={2}>{project.name}</Title></div>
        </div>
        <Tag color="purple">升压一体机</Tag>
      </div>
      <Segmented
        className="workspace-nav"
        block
        options={isLegacy ? LEGACY_STEPS : MODERN_STEPS}
        value={validSteps.includes(step) ? step : "source"}
        onChange={(value) => setStep(String(value))}
      />
      {config.isLoading ? <Skeleton active /> : !config.data?.available ? (
        <Alert type="error" showIcon message="升压一体机母版尚未部署或校验失败，请联系管理员" />
      ) : (
        <>
          {step === "basic" && isLegacy && (
            <BoostBasicInfo
              project={project}
              config={{ ...config.data, fields: config.data.fields.filter((f) => !["document_title", "scope_text"].includes(f.key)) }}
              onSaved={(updated) => refresh(updated)}
            />
          )}
          {step === "source" && (
            <SourceFileStep
              project={project}
              config={config.data}
              onChanged={() => refresh()}
              onNext={() => setStep(isLegacy ? "generate" : "info")}
              nextLabel={isLegacy ? "下一步：生成文档" : "下一步：信息确认"}
            />
          )}
          {step === "info" && !isLegacy && (
            <BoostInformation
              project={project}
              config={config.data}
              onSaved={(updated) => refresh(updated)}
              onGoSource={() => setStep("source")}
              onNext={() => setStep("generate")}
            />
          )}
          {step === "generate" && (
            <BoostGenerationPanel
              project={project}
              isAdmin={isAdmin}
              onNavigateStep={(target) => setStep(target === "source" ? "source" : isLegacy ? "basic" : "info")}
            />
          )}
        </>
      )}
    </main>
  );
}
