import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  DashboardOutlined,
  DownOutlined,
  DownloadOutlined,
  FileExcelOutlined,
  FileWordOutlined,
  FolderOpenOutlined,
  KeyOutlined,
  LogoutOutlined,
  MessageOutlined,
  PlusOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
  ThunderboltOutlined
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App as AntApp,
  Avatar,
  Badge,
  Button,
  Card,
  Col,
  Dropdown,
  Empty,
  Form,
  Input,
  Layout,
  Modal,
  Row,
  Segmented,
  Select,
  Skeleton,
  Space,
  Spin,
  Tag,
  Typography
} from "antd";
import type { MenuProps } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, setCsrfToken } from "./api";
import BrandLogo from "./components/BrandLogo";
import CreateProjectDialog from "./components/CreateProjectDialog";
import FeedbackModal from "./components/FeedbackModal";
import FeishuQrLogin from "./components/FeishuQrLogin";
import ProjectDeleteButton from "./components/ProjectDeleteButton";
import TestPeriodInput from "./components/TestPeriodInput";
import WorkerStatusBadge from "./components/WorkerStatusBadge";
import AdminCenter, { useAdminOverview } from "./features/admin/AdminCenter";
import BoostProjectCard from "./features/boost/BoostProjectCard";
import BoostWorkspace, { useBoostConfig } from "./features/boost/BoostWorkspace";
import CabinetPlanWorkspace, { CabinetPlanCard, useCabinetPlanConfig } from "./features/cabinet-plan/CabinetPlanWorkspace";
import type { CabinetPlanProject } from "./features/cabinet-plan/types";
import ProductPlanWorkspace, { ProductPlanCard, useProductPlanConfig } from "./features/product-plan/ProductPlanWorkspace";
import type { ProductPlanProject } from "./features/product-plan/types";
import { BUSINESSES, PLAN_TEMPLATES, type BusinessKind, type DocumentKind, type ProductPlanKind } from "./projectKinds";
import { navigateHash, parseHashRoute, type AppRoute } from "./hashRoute";
import { formatLocalDateTime } from "./time";
import type { BoostProject } from "./features/boost/types";
import GenerationPanel from "./features/generation/GenerationPanel";
import PhotoWorkspace from "./features/photos/PhotoWorkspace";
import TestSelection from "./features/test-selection/TestSelection";
import type { Project, TreeItem, User } from "./types";

const { Header, Content } = Layout;
const { Title, Text, Paragraph } = Typography;

function flatten(items: TreeItem[]): TreeItem[] {
  return items.flatMap((item) => [item, ...flatten(item.children)]);
}

function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const { message } = AntApp.useApp();
  const [busy, setBusy] = useState(false);
  const [localLogin, setLocalLogin] = useState(false);
  const providers = useQuery({
    queryKey: ["auth-providers"],
    queryFn: () => api<{ local: boolean; feishu: boolean }>("/api/auth/providers")
  });
  useEffect(() => {
    const error = new URLSearchParams(window.location.search).get("error");
    if (error) {
      message.error(`正泰飞讯登录失败：${error}`);
      window.history.replaceState({}, document.title, "/");
    }
  }, [message]);
  async function submit(values: { username: string; password: string }) {
    setBusy(true);
    try {
      const user = await api<User>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(values)
      });
      setCsrfToken(user.csrf_token);
      if (window.location.pathname !== "/") window.history.replaceState({}, document.title, "/");
      onLogin(user);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "登录失败");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-page">
      <div className="login-brand">
        <BrandLogo />
        <Title>把测试资料，变成可交付的 Word SOP</Title>
        <div className="login-points">
          <span><SafetyCertificateOutlined /> 原始模板结构受保护</span>
          <span><ThunderboltOutlined /> 图片自动旋转与排版</span>
          <span><FileWordOutlined /> 生成后仍可继续编辑</span>
        </div>
      </div>
      <Card className="login-card" bordered={false}>
        <Text type="secondary">欢迎回来</Text>
        <Title level={2}>登录 SOP 工作台</Title>
        {providers.isLoading ? <Skeleton active /> : providers.data?.feishu && !localLogin ? (
          <>
            <FeishuQrLogin />
            <Button type="link" size="small" className="login-switch" onClick={() => setLocalLogin(true)}>管理员账号登录</Button>
          </>
        ) : (
          <>
            <Form layout="vertical" onFinish={submit} size="large">
              <Form.Item name="username" label="用户名" rules={[{ required: true }]}>
                <Input autoComplete="username" />
              </Form.Item>
              <Form.Item name="password" label="密码" rules={[{ required: true }]}>
                <Input.Password autoComplete="current-password" />
              </Form.Item>
              <Button type="primary" htmlType="submit" loading={busy} block>登录</Button>
            </Form>
            {providers.data?.feishu && <Button type="link" size="small" className="login-switch" onClick={() => setLocalLogin(false)}>返回正泰飞讯扫码登录</Button>}
          </>
        )}
      </Card>
    </div>
  );
}

function ProjectList({
  onOpen,
  onOpenBoost,
  onOpenPlan,
  onOpenProductPlan,
}: {
  onOpen: (project: Project) => void;
  onOpenBoost: (project: BoostProject) => void;
  onOpenPlan: (project: CabinetPlanProject) => void;
  onOpenProductPlan: (project: ProductPlanProject) => void;
}) {
  const { message } = AntApp.useApp();
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [businessFilter, setBusinessFilter] = useState<"all" | BusinessKind>("all");
  const [docFilter, setDocFilter] = useState<"all" | DocumentKind>("all");
  const [keyword, setKeyword] = useState("");
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/api/projects") });
  const boostProjects = useQuery({ queryKey: ["boost-projects"], queryFn: () => api<BoostProject[]>("/api/boost/projects") });
  const boostConfig = useBoostConfig();
  const planConfig = useCabinetPlanConfig();
  const aioConfig = useProductPlanConfig("aio");
  const batteryBoxConfig = useProductPlanConfig("battery-box");
  const planProjects = useQuery({ queryKey: ["cabinet-plan-projects"], queryFn: () => api<CabinetPlanProject[]>("/api/cabinet-plans/projects") });
  const aioProjects = useQuery({ queryKey: ["product-plan-projects", "aio"], queryFn: () => api<ProductPlanProject[]>("/api/product-plans/aio/projects") });
  const batteryBoxProjects = useQuery({ queryKey: ["product-plan-projects", "battery-box"], queryFn: () => api<ProductPlanProject[]>("/api/product-plans/battery-box/projects") });
  const listItems = useMemo(
    () =>
      [
        ...(planProjects.data ?? []).map((project) => ({ kind: "cabinet-plan" as const, business: "cabinet" as BusinessKind, docType: "plan" as DocumentKind, project, updatedAt: project.updated_at })),
        ...(aioProjects.data ?? []).map((project) => ({ kind: "product-plan" as const, business: "aio" as BusinessKind, docType: "plan" as DocumentKind, project, updatedAt: project.updated_at })),
        ...(batteryBoxProjects.data ?? []).map((project) => ({ kind: "product-plan" as const, business: "battery-box" as BusinessKind, docType: "plan" as DocumentKind, project, updatedAt: project.updated_at })),
        ...(projects.data ?? []).map((project) => ({ kind: "cabinet" as const, business: "cabinet" as BusinessKind, docType: "report" as DocumentKind, project, updatedAt: project.updated_at })),
        ...(boostProjects.data ?? []).map((project) => ({ kind: "boost" as const, business: "boost" as BusinessKind, docType: "plan" as DocumentKind, project, updatedAt: project.updated_at }))
      ].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt)),
    [planProjects.data, aioProjects.data, batteryBoxProjects.data, projects.data, boostProjects.data]
  );
  const countsByBusiness = useMemo(() => {
    const counts: Record<string, number> = { all: listItems.length };
    for (const item of listItems) counts[item.business] = (counts[item.business] ?? 0) + 1;
    return counts;
  }, [listItems]);
  const showDocFilter = businessFilter === "all" || businessFilter === "cabinet";
  const filteredItems = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    return listItems.filter((item) => {
      if (businessFilter !== "all" && item.business !== businessFilter) return false;
      if (showDocFilter && docFilter !== "all" && item.docType !== docFilter) return false;
      if (!q) return true;
      return (
        item.project.name.toLowerCase().includes(q) ||
        (item.project.description || "").toLowerCase().includes(q)
      );
    });
  }, [listItems, businessFilter, docFilter, showDocFilter, keyword]);
  const createProductPlan = useMutation({
    mutationFn: ({ kind, name, description }: { kind: ProductPlanKind; name?: string; description?: string }) =>
      api<ProductPlanProject>(`/api/product-plans/${kind}/projects`, {
        method: "POST",
        body: JSON.stringify({ name: name || "", description: description || "" })
      }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["product-plan-projects", project.product_kind] });
      setModalOpen(false);
      onOpenProductPlan(project);
    },
    onError: (error) => message.error(error.message)
  });
  const createPlan = useMutation({
    mutationFn: (values: { name?: string; description?: string }) => api<CabinetPlanProject>("/api/cabinet-plans/projects", { method: "POST", body: JSON.stringify({ name: values.name || "", description: values.description || "" }) }),
    onSuccess: (project) => { queryClient.invalidateQueries({ queryKey: ["cabinet-plan-projects"] }); setModalOpen(false); onOpenPlan(project); },
    onError: (error) => message.error(error.message)
  });
  const createBoost = useMutation({
    mutationFn: (values: { name: string; description: string }) =>
      api<BoostProject>("/api/boost/projects", { method: "POST", body: JSON.stringify(values) }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["boost-projects"] });
      setModalOpen(false);
      onOpenBoost(project);
    },
    onError: (error) => message.error(error.message)
  });
  const create = useMutation({
    mutationFn: (values: { name: string; description: string }) =>
      api<Project>("/api/projects", { method: "POST", body: JSON.stringify(values) }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setModalOpen(false);
      onOpen(project);
    },
    onError: (error) => message.error(error.message)
  });
  const templateMenuItems: MenuProps["items"] = [
    {
      key: "hint",
      type: "group",
      label: "离线填写 Excel，完成后再新建项目上传",
      children: (
        [
          { kind: "cabinet" as const, available: Boolean(planConfig.data?.available) },
          { kind: "boost" as const, available: Boolean(boostConfig.data?.available) },
          { kind: "aio" as const, available: Boolean(aioConfig.data?.available) },
          { kind: "battery-box" as const, available: Boolean(batteryBoxConfig.data?.available) }
        ]
      ).map(({ kind, available }) => {
        const tpl = PLAN_TEMPLATES[kind];
        return {
          key: kind,
          disabled: !available,
          icon: <FileExcelOutlined style={{ color: available ? "#0f766e" : undefined }} />,
          label: (
            <a
              href={available ? tpl.href : undefined}
              className="template-menu-link"
              onClick={(e) => {
                if (!available) e.preventDefault();
              }}
            >
              <strong>{tpl.label}</strong>
              <small>{available ? tpl.subtitle : "模板暂不可用"}</small>
            </a>
          )
        };
      })
    }
  ];
  return (
    <main className="page-shell">
      <section className="hero-row">
        <div>
          <Text className="eyebrow">PROJECT WORKSPACE</Text>
          <Title>测试 SOP 项目</Title>
          <Paragraph>按业务创建测试报告或测试方案，上传资料并生成可编辑 Word。</Paragraph>
        </div>
        <Space size={10} wrap>
          <Dropdown menu={{ items: templateMenuItems }} trigger={["click"]} placement="bottomRight">
            <Button size="large" icon={<DownloadOutlined />}>
              下载标准模板 <DownOutlined style={{ fontSize: 11 }} />
            </Button>
          </Dropdown>
          <Button type="primary" size="large" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>新建项目</Button>
        </Space>
      </section>
      {listItems.length > 0 && (
        <section className="project-toolbar" aria-label="项目筛选与搜索">
          <div className="project-filter-tabs" role="tablist">
            {[
              { value: "all" as const, label: "全部" },
              ...BUSINESSES.map((b) => ({ value: b.value, label: b.label }))
            ].map((tab) => (
              <button
                key={tab.value}
                type="button"
                role="tab"
                aria-selected={businessFilter === tab.value}
                className={`project-filter-tab ${businessFilter === tab.value ? "is-active" : ""}`}
                onClick={() => {
                  setBusinessFilter(tab.value);
                  if (tab.value !== "all" && tab.value !== "cabinet") setDocFilter("all");
                }}
              >
                <span>{tab.label}</span>
                <span className="project-filter-count">{countsByBusiness[tab.value] ?? 0}</span>
              </button>
            ))}
          </div>
          <div className="project-toolbar-right">
            {showDocFilter && (
              <Select
                className="project-doc-filter"
                value={docFilter}
                onChange={(value) => setDocFilter(value)}
                options={[
                  { value: "all", label: "全部类型" },
                  { value: "report", label: "测试报告" },
                  { value: "plan", label: "测试方案" }
                ]}
              />
            )}
            <Input
              className="project-search"
              allowClear
              prefix={<SearchOutlined />}
              placeholder="搜索项目名称或说明"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
        </section>
      )}
      {projects.isLoading || boostProjects.isLoading || planProjects.isLoading || aioProjects.isLoading || batteryBoxProjects.isLoading ? <Skeleton active /> : filteredItems.length ? (
        <Row gutter={[18, 18]}>
          {filteredItems.map((item) => item.kind === "cabinet-plan" ? (
            <Col xs={24} lg={12} xl={8} key={`plan-${item.project.id}`}><CabinetPlanCard project={item.project} onOpen={onOpenPlan} onDeleted={() => queryClient.invalidateQueries({ queryKey: ["cabinet-plan-projects"] })} /></Col>
          ) : item.kind === "product-plan" ? (
            <Col xs={24} lg={12} xl={8} key={`pp-${item.project.product_kind}-${item.project.id}`}><ProductPlanCard project={item.project} onOpen={onOpenProductPlan} onDeleted={() => queryClient.invalidateQueries({ queryKey: ["product-plan-projects", item.project.product_kind] })} /></Col>
          ) : item.kind === "boost" ? (
            <Col xs={24} lg={12} xl={8} key={item.project.id}><BoostProjectCard project={item.project} onOpen={onOpenBoost} onDeleted={() => queryClient.invalidateQueries({ queryKey: ["boost-projects"] })} /></Col>
          ) : (
            <Col xs={24} lg={12} xl={8} key={item.project.id}>
              <Card className="project-card" hoverable onClick={() => onOpen(item.project)} actions={[<ProjectDeleteButton key="delete" name={item.project.name} path={`/api/projects/${item.project.id}`} onDeleted={() => queryClient.invalidateQueries({ queryKey: ["projects"] })} />]}>
                <div className="project-card-head"><div className="project-icon"><FolderOpenOutlined /></div><Space size={4} wrap><Tag color="blue">工商业柜</Tag><Tag color="green">测试报告</Tag></Space></div>
                <Title level={4} className="project-card-title" ellipsis={{ rows: 2, tooltip: item.project.name }}>{item.project.name}</Title>
                <Paragraph className="project-card-desc" ellipsis={{ rows: 2 }}>{item.project.description || "选择测试项目、上传照片，生成测试报告"}</Paragraph>
                <div className="project-card-footer">
                  <div className="project-stats"><span><b>{item.project.selected_test_item_ids.length}</b> 测试项</span><span><b>{item.project.photo_count}</b> 照片</span><span>版本 {item.project.document_version}</span></div>
                  <div className="project-updated">更新于 {formatLocalDateTime(item.project.updated_at)}</div>
                </div>
              </Card>
            </Col>
          ))}
        </Row>
      ) : listItems.length ? (
        <Empty description="当前筛选条件下没有匹配的项目">
          <Button onClick={() => { setBusinessFilter("all"); setDocFilter("all"); setKeyword(""); }}>清除筛选</Button>
        </Empty>
      ) : (
        <Empty description="还没有 SOP 项目">
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>立即新建第一个项目</Button>
        </Empty>
      )}
      {modalOpen && <CreateProjectDialog
        busy={create.isPending || createBoost.isPending || createPlan.isPending || createProductPlan.isPending}
        boostAvailable={Boolean(boostConfig.data?.available)}
        cabinetPlanAvailable={Boolean(planConfig.data?.available)}
        aioAvailable={Boolean(aioConfig.data?.available)}
        batteryBoxAvailable={Boolean(batteryBoxConfig.data?.available)}
        onCancel={() => setModalOpen(false)}
        onCreate={({ business, document, name, description }) => {
          const values = { name: name ?? "", description: description ?? "" };
          if (business === "cabinet" && document === "plan") createPlan.mutate(values);
          else if (business === "boost") createBoost.mutate(values);
          else if (business === "aio" || business === "battery-box") createProductPlan.mutate({ kind: business, ...values });
          else create.mutate(values);
        }}
      />}
    </main>
  );
}

function BasicInfo({ project, onSaved, onNext }: { project: Project; onSaved: (project: Project) => void; onNext: () => void }) {
  const { message } = AntApp.useApp();
  const [form] = Form.useForm();
  useEffect(() => form.setFieldsValue(project), [form, project]);
  const save = useMutation({
    mutationFn: (values: Record<string, string>) => api<Project>(`/api/projects/${project.id}`, {
      method: "PATCH",
      body: JSON.stringify({ ...values, revision: project.revision })
    }),
    onSuccess: (value) => { message.success("基础信息已保存"); onSaved(value); },
    onError: (error) => message.error(error.message)
  });
  return (
    <Card className="workspace-card" bordered={false}>
      <div className="section-heading"><div><Title level={3}>基础信息</Title><Text type="secondary">这些字段将写入封面、审批信息和样品信息表。</Text></div><Tag>自动映射 Word</Tag></div>
      <Form form={form} layout="vertical" onFinish={(values) => save.mutate(values)}>
        <Row gutter={18}>
          <Col xs={24} md={12}><Form.Item name="name" label="项目名称" rules={[{ required: true }]}><Input /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="document_title" label="文档名称" rules={[{ required: true }]}><Input /></Form.Item></Col>
          <Col xs={24} md={8}><Form.Item name="document_number" label="文档编号"><Input /></Form.Item></Col>
          <Col xs={24} md={8}><Form.Item name="document_version" label="版本"><Input /></Form.Item></Col>
          <Col xs={24} md={8}><Form.Item name="product_phase" label="产品阶段"><Input /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="test_period" label="测试时间"><TestPeriodInput /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="test_location" label="测试地点"><Input /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="testers" label="测试人员"><Input /></Form.Item></Col>
          <Col xs={24} md={6}><Form.Item name="product_model" label="产品型号"><Input /></Form.Item></Col>
          <Col xs={24} md={6}><Form.Item name="product_serial_no" label="产品序列号"><Input /></Form.Item></Col>
          <Col span={24}><Form.Item name="description" label="项目描述"><Input.TextArea rows={3} /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="product_info" label="产品信息（用于 AI 建议）"><Input.TextArea rows={4} /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="project_differences" label="项目差异（用于 AI 建议）"><Input.TextArea rows={4} /></Form.Item></Col>
        </Row>
        <div className="step-form-actions">
          <Button type="primary" htmlType="submit" loading={save.isPending}>保存基础信息</Button>
          <Button onClick={onNext}>下一步：测试项目 <ArrowRightOutlined /></Button>
        </div>
      </Form>
    </Card>
  );
}

function Workspace({
  initial,
  onBack,
  isAdmin,
  initialStep,
  onStepChange
}: {
  initial: Project;
  onBack: () => void;
  isAdmin: boolean;
  initialStep?: string;
  onStepChange?: (step: string) => void;
}) {
  const validSteps = ["basic", "tests", "photos", "generate"];
  const [project, setProject] = useState(initial);
  const [step, setStepState] = useState(initialStep && validSteps.includes(initialStep) ? initialStep : "basic");
  useEffect(() => {
    setProject(initial);
  }, [initial.id]);
  useEffect(() => {
    if (initialStep && validSteps.includes(initialStep) && initialStep !== step) setStepState(initialStep);
  }, [initialStep]);
  const selectionFlushRef = useRef<(() => Promise<boolean>) | null>(null);
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => api<{ items: TreeItem[] }>("/api/templates/1/test-items") });
  const flat = useMemo(() => flatten(catalog.data?.items ?? []), [catalog.data]);
  const selectedLeaves = flat.filter((item) => item.node_type === "LEAF" && project.selected_test_item_ids.includes(item.id));
  const steps = [
    { value: "basic", label: "01 基础信息" },
    { value: "tests", label: "02 测试项目" },
    { value: "photos", label: "03 测试资料" },
    { value: "generate", label: "04 生成文档" }
  ];
  async function changeStep(value: string) {
    if (step === "tests" && value !== "tests" && selectionFlushRef.current) {
      const saved = await selectionFlushRef.current();
      if (!saved) return;
    }
    setStepState(value);
    onStepChange?.(value);
  }
  return (
    <main className="workspace-shell">
      <div className="workspace-top">
        <div className="workspace-top-left">
          <Button type="text" className="workspace-top-back" icon={<ArrowLeftOutlined />} onClick={onBack}>返回项目列表</Button>
          <div><Text className="eyebrow">工商业柜 · 测试报告</Text><Title level={2}>{project.name}</Title></div>
        </div>
        <Tag color="green">工商业柜 · 测试报告</Tag>
      </div>
      <Segmented className="workspace-nav" block options={steps} value={step} onChange={(value) => void changeStep(String(value))} />
      {step === "basic" && (
        <BasicInfo
          project={project}
          onSaved={(updated) => { setProject(updated); api(`/api/projects/${project.id}/ai-advice`, { method: "POST" }).catch(() => undefined); }}
          onNext={() => void changeStep("tests")}
        />
      )}
      {step === "tests" && (catalog.isLoading ? <Skeleton active /> : (
        <TestSelection
          project={project}
          tree={catalog.data?.items ?? []}
          onSaved={(data) => setProject((current) => ({ ...current, ...data }))}
          flushRef={selectionFlushRef}
          onNext={() => void changeStep("photos")}
        />
      ))}
      {step === "photos" && (
        <PhotoWorkspace
          project={project}
          leafItems={selectedLeaves}
          onNext={() => void changeStep("generate")}
          onGoTests={() => void changeStep("tests")}
        />
      )}
      {step === "generate" && (
        <GenerationPanel
          project={project}
          isAdmin={isAdmin}
          onNavigateStep={(target) => void changeStep(target)}
        />
      )}
    </main>
  );
}

function ChangePassword({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { message } = AntApp.useApp();
  const [form] = Form.useForm();
  const change = useMutation({
    mutationFn: (values: { current_password: string; new_password: string }) =>
      api("/api/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password: values.current_password, new_password: values.new_password })
      }),
    onSuccess: () => { form.resetFields(); message.success("密码已修改，其他设备上的登录已失效"); onClose(); },
    onError: (error) => message.error(error.message)
  });
  return (
    <Modal title="修改密码" open={open} onCancel={() => { form.resetFields(); onClose(); }} footer={null} destroyOnHidden>
      <Form form={form} layout="vertical" onFinish={(values) => change.mutate(values)}>
        <Form.Item name="current_password" label="当前密码" rules={[{ required: true, message: "请输入当前密码" }]}>
          <Input.Password autoComplete="current-password" />
        </Form.Item>
        <Form.Item name="new_password" label="新密码" rules={[{ required: true, message: "请输入新密码" }, { min: 10, message: "新密码至少 10 位" }]}>
          <Input.Password autoComplete="new-password" />
        </Form.Item>
        <Form.Item
          name="confirm_password"
          label="确认新密码"
          dependencies={["new_password"]}
          rules={[
            { required: true, message: "请再次输入新密码" },
            ({ getFieldValue }) => ({
              validator: (_rule, value) => !value || value === getFieldValue("new_password") ? Promise.resolve() : Promise.reject(new Error("两次输入的新密码不一致"))
            })
          ]}
        >
          <Input.Password autoComplete="new-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={change.isPending} block>确认修改</Button>
      </Form>
    </Modal>
  );
}

function RouteWorkspace({
  route,
  cached,
  onBack,
  onStepChange,
  isAdmin
}: {
  route: Exclude<AppRoute, { kind: "list" } | { kind: "admin" }>;
  cached?: Project | BoostProject | CabinetPlanProject | ProductPlanProject;
  onBack: () => void;
  onStepChange: (step: string) => void;
  isAdmin: boolean;
}) {
  const endpoint =
    route.kind === "cabinet"
      ? `/api/projects/${route.id}`
      : route.kind === "boost"
        ? `/api/boost/projects/${route.id}`
        : route.kind === "cabinet-plan"
          ? `/api/cabinet-plans/projects/${route.id}`
          : `/api/product-plans/${route.kind}/projects/${route.id}`;
  const hasMatchingCache = cached && cached.id === route.id;
  const query = useQuery({
    queryKey: ["route-project", route.kind, route.id],
    queryFn: () => api<Project | BoostProject | CabinetPlanProject | ProductPlanProject>(endpoint),
    enabled: !hasMatchingCache,
    retry: false
  });
  const data = hasMatchingCache ? cached : query.data;
  if (!data) {
    if (query.isError) {
      return (
        <main className="workspace-shell">
          <Alert
            type="error"
            showIcon
            message="项目不存在或无权访问"
            description={query.error instanceof Error ? query.error.message : "请返回项目列表重新选择"}
            action={<Button type="primary" size="small" onClick={onBack}>返回项目列表</Button>}
          />
        </main>
      );
    }
    return <div className="center-screen"><Spin size="large" /></div>;
  }
  if (route.kind === "cabinet") {
    return <Workspace initial={data as Project} onBack={onBack} isAdmin={isAdmin} initialStep={route.step} onStepChange={onStepChange} />;
  }
  if (route.kind === "boost") {
    return <BoostWorkspace initial={data as BoostProject} onBack={onBack} isAdmin={isAdmin} initialStep={route.step} onStepChange={onStepChange} />;
  }
  if (route.kind === "cabinet-plan") {
    return <CabinetPlanWorkspace initial={data as CabinetPlanProject} onBack={onBack} isAdmin={isAdmin} initialStep={route.step} onStepChange={onStepChange} />;
  }
  return <ProductPlanWorkspace initial={data as ProductPlanProject} onBack={onBack} isAdmin={isAdmin} initialStep={route.step} onStepChange={onStepChange} />;
}

function AppContent() {
  const [user, setUser] = useState<User>();
  const [checking, setChecking] = useState(true);
  const [route, setRoute] = useState<AppRoute>(() => parseHashRoute(window.location.hash));
  const [cachedProject, setCachedProject] = useState<Project | BoostProject | CabinetPlanProject | ProductPlanProject>();
  const [passwordModal, setPasswordModal] = useState(false);
  const [feedbackModal, setFeedbackModal] = useState<{ open: boolean; tab: "submit" | "mine" }>({ open: false, tab: "submit" });
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";
  const adminOverview = useAdminOverview(Boolean(isAdmin));

  useEffect(() => {
    const onHashChange = () => setRoute(parseHashRoute(window.location.hash));
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  useEffect(() => {
    api<User>("/api/auth/me")
      .then((value) => { setCsrfToken(value.csrf_token); setUser(value); })
      .catch((error) => { if (!(error instanceof ApiError) || error.status !== 401) console.error(error); })
      .finally(() => setChecking(false));
  }, []);
  if (checking) return <div className="center-screen"><Spin size="large" /></div>;
  if (!user) return <Login onLogin={setUser} />;

  function openRoute(next: AppRoute, project?: Project | BoostProject | CabinetPlanProject | ProductPlanProject) {
    setCachedProject(project);
    setRoute(next);
    navigateHash(next);
  }
  function goHome() {
    setCachedProject(undefined);
    setRoute({ kind: "list" });
    navigateHash({ kind: "list" });
  }
  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    setCsrfToken();
    setCachedProject(undefined);
    setRoute({ kind: "list" });
    navigateHash({ kind: "list" }, true);
    queryClient.clear();
    setUser(undefined);
  }

  const inWorkspace = route.kind !== "list";
  const adminAlertCount =
    (adminOverview.data?.alerts.open_feedbacks ?? 0) +
    (adminOverview.data?.alerts.failed_tasks_7d ?? 0) +
    (adminOverview.data?.alerts.failed_sources_7d ?? 0);

  const feedbackContext =
    route.kind === "list" || route.kind === "admin"
      ? { kind: route.kind }
      : {
          kind: route.kind,
          projectId: route.id,
          projectName: cachedProject && cachedProject.id === route.id ? cachedProject.name : "",
          step: route.step || ""
        };

  const userMenuItems: MenuProps["items"] = [
    {
      key: "profile",
      disabled: true,
      label: (
        <div className="user-menu-profile">
          <strong>{user.display_name}</strong>
          <span>{isAdmin ? "系统管理员" : "普通成员"}</span>
        </div>
      )
    },
    { type: "divider" },
    ...(user.can_change_password
      ? [
          {
            key: "password",
            icon: <KeyOutlined />,
            label: "修改密码",
            onClick: () => setPasswordModal(true)
          }
        ]
      : []),
    {
      key: "my-feedback",
      icon: <MessageOutlined />,
      label: "我的反馈记录",
      onClick: () => setFeedbackModal({ open: true, tab: "mine" })
    },
    { type: "divider" },
    {
      key: "logout",
      icon: <LogoutOutlined />,
      label: "退出登录",
      danger: true,
      onClick: () => void logout()
    }
  ];

  return (
    <Layout className="app-layout">
      <Header className="app-header">
        <button
          type="button"
          className={`header-brand ${inWorkspace ? "is-clickable" : ""}`}
          onClick={inWorkspace ? goHome : undefined}
          title={inWorkspace ? "返回项目列表" : undefined}
        >
          <BrandLogo compact />
          <div><b>SOP 智能生成</b><small>DOCUMENT ENGINE</small></div>
        </button>
        <div className="header-actions">
          <WorkerStatusBadge />
          <Button
            type="text"
            size="small"
            className="header-tool-btn"
            icon={<MessageOutlined />}
            onClick={() => setFeedbackModal({ open: true, tab: "submit" })}
          >
            反馈
          </Button>
          {isAdmin && (
            <Badge count={adminAlertCount} size="small" offset={[-2, 2]}>
              <button
                type="button"
                className={`header-admin-btn ${route.kind === "admin" ? "is-active" : ""}`}
                onClick={() => openRoute({ kind: "admin", tab: "overview" })}
              >
                <DashboardOutlined />
                <span>管理中心</span>
              </button>
            </Badge>
          )}
          <span className="header-divider" aria-hidden="true" />
          <Dropdown menu={{ items: userMenuItems }} trigger={["click"]} placement="bottomRight">
            <button type="button" className="header-user-pill" aria-label="个人菜单">
              <Avatar size={26} className="header-user-avatar">
                {user.display_name.slice(0, 1).toUpperCase()}
              </Avatar>
              <span className="header-user-name">{user.display_name}</span>
              {isAdmin && <span className="header-role-chip">管理员</span>}
              <DownOutlined className="header-user-caret" />
            </button>
          </Dropdown>
        </div>
      </Header>
      <Content>
        {route.kind === "admin" ? (
          isAdmin ? (
            <AdminCenter
              currentUserId={user.id}
              initialTab={route.tab}
              onTabChange={(tab) => {
                const updated: AppRoute = { kind: "admin", tab };
                setRoute(updated);
                navigateHash(updated, true);
              }}
              onBack={goHome}
            />
          ) : (
            <main className="workspace-shell">
              <Alert
                type="warning"
                showIcon
                message="仅管理员可访问管理中心"
                action={<Button type="primary" size="small" onClick={goHome}>返回项目列表</Button>}
              />
            </main>
          )
        ) : route.kind !== "list" ? (
          <RouteWorkspace
            key={`${route.kind}:${route.id}`}
            route={route}
            cached={cachedProject}
            onBack={goHome}
            onStepChange={(step) => {
              const updated: AppRoute = { ...route, step };
              setRoute(updated);
              navigateHash(updated, true);
            }}
            isAdmin={isAdmin}
          />
        ) : (
          <ProjectList
            onOpen={(p) => openRoute({ kind: "cabinet", id: p.id, step: "basic" }, p)}
            onOpenBoost={(p) => openRoute({ kind: "boost", id: p.id, step: "source" }, p)}
            onOpenPlan={(p) => openRoute({ kind: "cabinet-plan", id: p.id, step: "source" }, p)}
            onOpenProductPlan={(p) => openRoute({ kind: p.product_kind, id: p.id, step: "source" }, p)}
          />
        )}
      </Content>
      <ChangePassword open={passwordModal} onClose={() => setPasswordModal(false)} />
      <FeedbackModal
        open={feedbackModal.open}
        initialTab={feedbackModal.tab}
        context={feedbackContext}
        onClose={() => setFeedbackModal((prev) => ({ ...prev, open: false }))}
      />
    </Layout>
  );
}

export default function App() {
  return <AntApp><AppContent /></AntApp>;
}
