import {
  AlertOutlined,
  ArrowLeftOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DownloadOutlined,
  FileExcelOutlined,
  FileWordOutlined,
  FolderOpenOutlined,
  MessageOutlined,
  ReloadOutlined,
  SearchOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  App as AntApp,
  Avatar,
  Badge,
  Button,
  Card,
  Col,
  Collapse,
  Empty,
  Form,
  Input,
  List,
  Row,
  Segmented,
  Select,
  Skeleton,
  Space,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { useMemo, useState } from "react";
import { api } from "../../api";
import type { AdminTab } from "../../hashRoute";
import { formatLocalDateTime } from "../../time";
import type { ManagedUser } from "../../types";

const { Title, Text, Paragraph } = Typography;

export type AdminOverview = {
  users: { total: number; active_7d: number };
  projects: { total: number; by_kind: Record<string, number> };
  documents: { total_generated: number; generated_7d: number };
  alerts: {
    failed_tasks_7d: number;
    queued_or_running_tasks: number;
    failed_sources_7d: number;
    open_feedbacks: number;
  };
  recent_activity: Array<{
    id: string;
    actor_user_id: string | null;
    actor_name: string;
    action: string;
    resource_type: string;
    resource_id: string | null;
    details: Record<string, unknown>;
    created_at: string;
  }>;
};

type AdminProjectRow = {
  id: string;
  kind: string;
  business_label: string;
  doc_label: string;
  name: string;
  description: string;
  owner_id: string;
  owner_name: string;
  stage: "empty" | "parse_error" | "ready" | "generating" | "generated" | "failed";
  source_file: {
    id: string;
    original_filename: string;
    status: string;
    error_count: number;
    warning_count: number;
    chapter_count: number;
    image_count: number;
    created_at: string;
  } | null;
  latest_task: {
    id: string;
    status: string;
    error_code: string | null;
    error_detail: string | null;
    created_at: string;
    completed_at: string | null;
  } | null;
  latest_document: { id: string; created_at: string } | null;
  generated_count: number;
  created_at: string;
  updated_at: string;
};

type AdminTaskRow = {
  id: string;
  kind: string;
  business_label: string;
  doc_label: string;
  project_id: string;
  project_name: string;
  owner_id: string;
  owner_name: string;
  status: string;
  phase: string;
  progress_percent: number;
  progress_message: string;
  error_code: string | null;
  error_detail: string | null;
  attempts: number;
  duration_seconds: number | null;
  document_id: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
};

type AdminSourceIssueRow = {
  id: string;
  kind: string;
  business_label: string;
  doc_label: string;
  project_id: string;
  project_name: string;
  owner_name: string;
  original_filename: string;
  status: string;
  error_count: number;
  warning_count: number;
  issues: Array<{ severity?: string; sheet?: string; cell?: string; code?: string; message?: string }>;
  created_at: string;
};

type AdminFeedbackRow = {
  id: string;
  user_id: string;
  user_name: string;
  category: string;
  content: string;
  context_kind: string;
  context_project_id: string;
  context_project_name: string;
  context_step: string;
  status: "open" | "resolved";
  admin_note: string;
  resolved_by_name: string | null;
  resolved_at: string | null;
  created_at: string;
};

const KIND_LABELS: Record<string, string> = {
  cabinet: "工商业柜 · 测试报告",
  "cabinet-plan": "工商业柜 · 测试方案",
  boost: "升压一体机 · 测试方案",
  aio: "All in One · 测试方案",
  "battery-box": "电池箱 · 测试方案",
};

const ACTION_LABELS: Record<string, string> = {
  "auth.login": "登录系统",
  "auth.password.change": "修改密码",
  "feedback.create": "提交问题反馈",
  "admin.feedback.update": "处理用户反馈",
  "admin.user.create": "创建本地账号",
  "admin.user.update": "变更账号权限/状态",
  "admin.inspect.source_file": "排障下载原始 Excel",
  "admin.inspect.document": "排障下载生成 Word",
  "template.approve": "批准母版模板",
  "project.create": "新建测试报告项目",
  "project.delete": "删除测试报告项目",
  "boost.project.create": "新建升压一体机方案",
  "boost.project.delete": "删除升压一体机方案",
  "cabinet_plan.project.create": "新建工商业柜方案",
  "cabinet_plan.project.delete": "删除工商业柜方案",
  "product_plan.project.create": "新建产品测试方案",
  "product_plan.project.delete": "删除产品测试方案",
};

const CATEGORY_LABELS: Record<string, string> = {
  bug: "报错 / 故障",
  template: "模板 / 排版",
  suggestion: "体验建议",
  other: "其他",
};

function renderStageTag(row: AdminProjectRow) {
  switch (row.stage) {
    case "failed":
      return <Tag color="error">生成失败</Tag>;
    case "parse_error":
      return <Tag color="error">Excel 有错误</Tag>;
    case "generating":
      return <Tag color="processing">生成中</Tag>;
    case "generated":
      return <Tag color="success">已生成 {row.generated_count} 次</Tag>;
    case "empty":
      return <Tag>待上传 Excel</Tag>;
    default:
      return <Tag color="cyan">编辑中</Tag>;
  }
}

function renderTaskStatus(status: string) {
  if (status === "succeeded") return <Tag color="success">成功</Tag>;
  if (status === "failed") return <Tag color="error">失败</Tag>;
  if (status === "running") return <Tag color="processing">执行中</Tag>;
  return <Tag color="warning">排队中</Tag>;
}

export function useAdminOverview(enabled: boolean) {
  return useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => api<AdminOverview>("/api/admin/overview"),
    enabled,
    refetchInterval: enabled ? 30_000 : false,
  });
}

export default function AdminCenter({
  currentUserId,
  initialTab = "overview",
  onTabChange,
  onBack,
}: {
  currentUserId: string;
  initialTab?: AdminTab;
  onTabChange: (tab: AdminTab) => void;
  onBack: () => void;
}) {
  const { message } = AntApp.useApp();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<AdminTab>(initialTab);

  // Filters
  const [taskStatus, setTaskStatus] = useState<string>("all");
  const [taskKind, setTaskKind] = useState<string>("all");
  const [onlySourceErrors, setOnlySourceErrors] = useState<boolean>(true);
  const [projKind, setProjKind] = useState<string>("all");
  const [projOwner, setProjOwner] = useState<string>("all");
  const [projOnlyIssues, setProjOnlyIssues] = useState<boolean>(false);
  const [projKeyword, setProjKeyword] = useState<string>("");
  const [feedbackStatus, setFeedbackStatus] = useState<string>("open");
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [userForm] = Form.useForm();

  function selectTab(next: AdminTab) {
    setTab(next);
    onTabChange(next);
  }

  const overview = useAdminOverview(true);
  const users = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => api<ManagedUser[]>("/api/admin/users"),
  });
  const tasks = useQuery({
    queryKey: ["admin-tasks", taskStatus, taskKind],
    queryFn: () =>
      api<AdminTaskRow[]>(
        `/api/admin/tasks?status=${encodeURIComponent(taskStatus)}&kind=${encodeURIComponent(taskKind)}`
      ),
    enabled: tab === "issues",
  });
  const sourceIssues = useQuery({
    queryKey: ["admin-source-issues", onlySourceErrors],
    queryFn: () => api<AdminSourceIssueRow[]>(`/api/admin/source-issues?only_errors=${onlySourceErrors}`),
    enabled: tab === "issues",
  });
  const projects = useQuery({
    queryKey: ["admin-projects", projKind, projOwner, projOnlyIssues],
    queryFn: () => {
      const params = new URLSearchParams();
      if (projKind !== "all") params.set("kind", projKind);
      if (projOwner !== "all") params.set("owner_id", projOwner);
      if (projOnlyIssues) params.set("only_issues", "true");
      return api<AdminProjectRow[]>(`/api/admin/projects?${params.toString()}`);
    },
    enabled: tab === "projects",
  });
  const feedbacks = useQuery({
    queryKey: ["admin-feedbacks", feedbackStatus],
    queryFn: () => api<AdminFeedbackRow[]>(`/api/admin/feedbacks?status=${encodeURIComponent(feedbackStatus)}`),
    enabled: tab === "feedbacks",
  });

  const filteredProjects = useMemo(() => {
    const q = projKeyword.trim().toLowerCase();
    const list = projects.data ?? [];
    if (!q) return list;
    return list.filter(
      (item) =>
        item.name.toLowerCase().includes(q) ||
        item.owner_name.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q)
    );
  }, [projects.data, projKeyword]);

  const updateFeedback = useMutation({
    mutationFn: ({ id, status, admin_note }: { id: string; status?: "open" | "resolved"; admin_note?: string }) =>
      api(`/api/admin/feedbacks/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, admin_note }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-feedbacks"] });
      queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
      message.success("反馈状态已更新");
    },
    onError: (err) => message.error(err.message),
  });

  const createUser = useMutation({
    mutationFn: (values: { username: string; display_name: string; password: string }) =>
      api("/api/admin/users", { method: "POST", body: JSON.stringify(values) }),
    onSuccess: () => {
      userForm.resetFields();
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
      message.success("本地账号已创建");
    },
    onError: (err) => message.error(err.message),
  });

  const updateUser = useMutation({
    mutationFn: ({ id, role, is_active }: { id: string; role?: string; is_active?: boolean }) =>
      api(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify({ role, is_active }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      message.success("账号设置已更新");
    },
    onError: (err) => message.error(err.message),
  });

  function refreshAll() {
    queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
    queryClient.invalidateQueries({ queryKey: ["admin-tasks"] });
    queryClient.invalidateQueries({ queryKey: ["admin-source-issues"] });
    queryClient.invalidateQueries({ queryKey: ["admin-projects"] });
    queryClient.invalidateQueries({ queryKey: ["admin-feedbacks"] });
    queryClient.invalidateQueries({ queryKey: ["admin-users"] });
  }

  const alerts = overview.data?.alerts;
  const issueBadgeCount = (alerts?.failed_tasks_7d ?? 0) + (alerts?.failed_sources_7d ?? 0);
  const openFeedbackCount = alerts?.open_feedbacks ?? 0;

  return (
    <main className="workspace-shell">
      <div className="workspace-top">
        <div className="workspace-top-left">
          <Button type="link" icon={<ArrowLeftOutlined />} className="workspace-top-back" onClick={onBack}>
            返回我的项目
          </Button>
          <Title level={2}>管理中心</Title>
          <Text type="secondary">全局使用态势、异常监控、只读排障下载（记录审计日志）与用户反馈闭环</Text>
        </div>
        <Button icon={<ReloadOutlined />} onClick={refreshAll}>
          刷新数据
        </Button>
      </div>

      <Segmented
        className="workspace-nav"
        size="large"
        value={tab}
        onChange={(v) => selectTab(v as AdminTab)}
        options={[
          { label: "运营概览", value: "overview" },
          {
            label: (
              <Space size={6}>
                <span>异常雷达</span>
                {issueBadgeCount > 0 && <Badge count={issueBadgeCount} size="small" />}
              </Space>
            ),
            value: "issues",
          },
          { label: "全部项目", value: "projects" },
          {
            label: (
              <Space size={6}>
                <span>用户反馈</span>
                {openFeedbackCount > 0 && <Badge count={openFeedbackCount} size="small" />}
              </Space>
            ),
            value: "feedbacks",
          },
          { label: "账号管理", value: "users" },
        ]}
      />

      {tab === "overview" && (
        <>
          {overview.isLoading ? (
            <Skeleton active />
          ) : (
            overview.data && (
              <>
                <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
                  <Col xs={24} sm={12} lg={6}>
                    <Card className="admin-kpi-card" bordered={false} onClick={() => selectTab("users")}>
                      <div className="admin-kpi-head">
                        <Text type="secondary">活跃用户</Text>
                        <TeamOutlined className="admin-kpi-icon" />
                      </div>
                      <div className="admin-kpi-value">{overview.data.users.active_7d}</div>
                      <Text type="secondary">近 7 天活跃 / 共 {overview.data.users.total} 个账号</Text>
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} lg={6}>
                    <Card className="admin-kpi-card" bordered={false} onClick={() => selectTab("projects")}>
                      <div className="admin-kpi-head">
                        <Text type="secondary">全系统项目</Text>
                        <FolderOpenOutlined className="admin-kpi-icon" />
                      </div>
                      <div className="admin-kpi-value">{overview.data.projects.total}</div>
                      <div className="admin-kpi-tags">
                        {Object.entries(overview.data.projects.by_kind).map(([k, count]) =>
                          count > 0 ? (
                            <Tag key={k} style={{ margin: 0 }}>
                              {KIND_LABELS[k]?.split(" · ")[0]} {count}
                            </Tag>
                          ) : null
                        )}
                      </div>
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} lg={6}>
                    <Card className="admin-kpi-card" bordered={false} onClick={() => selectTab("issues")}>
                      <div className="admin-kpi-head">
                        <Text type="secondary">已生成 Word</Text>
                        <FileWordOutlined className="admin-kpi-icon" />
                      </div>
                      <div className="admin-kpi-value">{overview.data.documents.total_generated}</div>
                      <Text type="secondary">近 7 天新生成 {overview.data.documents.generated_7d} 份</Text>
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} lg={6}>
                    <Card
                      className={`admin-kpi-card ${issueBadgeCount + openFeedbackCount > 0 ? "is-alert" : ""}`}
                      bordered={false}
                      onClick={() => selectTab(openFeedbackCount > 0 ? "feedbacks" : "issues")}
                    >
                      <div className="admin-kpi-head">
                        <Text type="secondary">近 7 天异常与待办</Text>
                        <AlertOutlined className="admin-kpi-icon" />
                      </div>
                      <div className="admin-kpi-value">{issueBadgeCount + openFeedbackCount}</div>
                      <Text type="secondary">
                        失败任务 {overview.data.alerts.failed_tasks_7d} · 解析错 {overview.data.alerts.failed_sources_7d} · 待办反馈{" "}
                        {overview.data.alerts.open_feedbacks}
                      </Text>
                    </Card>
                  </Col>
                </Row>

                <Card className="workspace-card" bordered={false}>
                  <div className="section-heading">
                    <div>
                      <Title level={4}>近期动态流</Title>
                      <Text type="secondary">按时间倒序展示全系统关键操作（登录、建项、反馈、排障下载等）</Text>
                    </div>
                  </div>
                  <List
                    dataSource={overview.data.recent_activity}
                    locale={{ emptyText: <Empty description="暂无动态记录" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
                    renderItem={(ev) => (
                      <List.Item>
                        <Space wrap>
                          <Avatar size="small" style={{ background: "#0f766e" }}>
                            {ev.actor_name.slice(0, 1)}
                          </Avatar>
                          <Text strong>{ev.actor_name}</Text>
                          <Tag color={ev.action.startsWith("admin.inspect") ? "gold" : "default"}>
                            {ACTION_LABELS[ev.action] || ev.action}
                          </Tag>
                          {typeof ev.details?.filename === "string" && (
                            <Text type="secondary">{ev.details.filename}</Text>
                          )}
                          {typeof ev.details?.context_project_name === "string" && ev.details.context_project_name && (
                            <Text type="secondary">项目：{ev.details.context_project_name}</Text>
                          )}
                        </Space>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {formatLocalDateTime(ev.created_at)}
                        </Text>
                      </List.Item>
                    )}
                  />
                </Card>
              </>
            )
          )}
        </>
      )}

      {tab === "issues" && (
        <>
          <Card className="workspace-card" bordered={false}>
            <div className="section-heading">
              <div>
                <Title level={4}>Word 生成任务监控</Title>
                <Text type="secondary">查看全系统生成队列、失败错误码与耗时；支持只读下载成品复现排版问题</Text>
              </div>
              <Space wrap>
                <Segmented
                  value={taskStatus}
                  onChange={(v) => setTaskStatus(String(v))}
                  options={[
                    { label: "全部", value: "all" },
                    { label: "失败", value: "failed" },
                    { label: "进行中", value: "active" },
                    { label: "成功", value: "succeeded" },
                  ]}
                />
                <Select
                  style={{ width: 170 }}
                  value={taskKind}
                  onChange={setTaskKind}
                  options={[
                    { label: "全部业务", value: "all" },
                    ...Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label })),
                  ]}
                />
              </Space>
            </div>
            <Table<AdminTaskRow>
              rowKey="id"
              size="middle"
              loading={tasks.isLoading}
              dataSource={tasks.data ?? []}
              pagination={{ pageSize: 10 }}
              scroll={{ x: 920 }}
              columns={[
                {
                  title: "项目 / 业务",
                  key: "project",
                  render: (_, row) => (
                    <div>
                      <Text strong>{row.project_name}</Text>
                      <div>
                        <Tag style={{ marginTop: 4 }}>{row.business_label}</Tag>
                        <Tag color="cyan">{row.doc_label}</Tag>
                      </div>
                    </div>
                  ),
                },
                { title: "提交人", dataIndex: "owner_name", width: 100 },
                {
                  title: "状态",
                  key: "status",
                  width: 110,
                  render: (_, row) => renderTaskStatus(row.status),
                },
                {
                  title: "错误 / 进度详情",
                  key: "detail",
                  render: (_, row) =>
                    row.status === "failed" ? (
                      <div>
                        {row.error_code && <Tag color="red">{row.error_code}</Tag>}
                        <Text type="danger" style={{ fontSize: 12 }}>
                          {row.error_detail || row.progress_message}
                        </Text>
                      </div>
                    ) : (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {row.progress_message}
                        {row.duration_seconds !== null ? ` · 耗时 ${row.duration_seconds}s` : ""}
                      </Text>
                    ),
                },
                {
                  title: "时间",
                  dataIndex: "created_at",
                  width: 155,
                  render: (v: string) => <Text type="secondary">{formatLocalDateTime(v)}</Text>,
                },
                {
                  title: "排障",
                  key: "action",
                  width: 110,
                  render: (_, row) =>
                    row.document_id ? (
                      <Tooltip title="只读下载该生成的 Word（会记录审计日志）">
                        <Button
                          size="small"
                          icon={<DownloadOutlined />}
                          href={`/api/admin/documents/${row.kind}/${row.document_id}/download`}
                        >
                          Word
                        </Button>
                      </Tooltip>
                    ) : (
                      <Text type="secondary">—</Text>
                    ),
                },
              ]}
            />
          </Card>

          <Card className="workspace-card" bordered={false}>
            <div className="section-heading">
              <div>
                <Title level={4}>Excel 解析报错与提醒汇总</Title>
                <Text type="secondary">高频出现的单元格报错往往说明模板填写说明还可以优化</Text>
              </div>
              <Space>
                <Text type="secondary">仅看有报错/提醒</Text>
                <Switch checked={onlySourceErrors} onChange={setOnlySourceErrors} />
              </Space>
            </div>
            <List
              loading={sourceIssues.isLoading}
              dataSource={sourceIssues.data ?? []}
              locale={{ emptyText: <Empty description="暂无 Excel 解析异常记录" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
              renderItem={(src) => (
                <List.Item
                  actions={[
                    <Tooltip key="dl" title="只读下载该原始 Excel 用于本地复现（记录审计日志）">
                      <Button
                        size="small"
                        icon={<FileExcelOutlined />}
                        href={`/api/admin/source-files/${src.kind}/${src.id}/download`}
                      >
                        下载 Excel
                      </Button>
                    </Tooltip>,
                  ]}
                >
                  <div style={{ width: "100%" }}>
                    <Space wrap size={6}>
                      <Text strong>{src.project_name}</Text>
                      <Tag>{src.business_label}</Tag>
                      <Text type="secondary">上传人：{src.owner_name}</Text>
                      <Text type="secondary">{src.original_filename}</Text>
                      {src.error_count > 0 && <Tag color="error">{src.error_count} 个错误</Tag>}
                      {src.warning_count > 0 && <Tag color="warning">{src.warning_count} 条提醒</Tag>}
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {formatLocalDateTime(src.created_at)}
                      </Text>
                    </Space>
                    {src.issues.length > 0 && (
                      <Collapse
                        size="small"
                        ghost
                        style={{ marginTop: 6 }}
                        items={[
                          {
                            key: "issues",
                            label: `查看 ${src.issues.length} 条具体定位`,
                            children: (
                              <ul className="admin-issue-ul">
                                {src.issues.slice(0, 20).map((issue, idx) => (
                                  <li key={idx}>
                                    <Tag color={issue.severity === "error" ? "error" : "warning"}>
                                      {issue.severity === "error" ? "错误" : "提醒"}
                                    </Tag>
                                    {(issue.sheet || issue.cell) && (
                                      <Text code style={{ marginRight: 6 }}>
                                        {[issue.sheet, issue.cell].filter(Boolean).join("!")}
                                      </Text>
                                    )}
                                    <Text>{issue.message || issue.code}</Text>
                                  </li>
                                ))}
                              </ul>
                            ),
                          },
                        ]}
                      />
                    )}
                  </div>
                </List.Item>
              )}
            />
          </Card>
        </>
      )}

      {tab === "projects" && (
        <Card className="workspace-card" bordered={false}>
          <div className="section-heading">
            <div>
              <Title level={4}>全系统项目台账（只读）</Title>
              <Text type="secondary">管理员可查看全部项目进度并按需下载文件排障，但不会修改或删除用户数据</Text>
            </div>
          </div>
          <Space wrap style={{ marginBottom: 16 }}>
            <Select
              style={{ width: 180 }}
              value={projKind}
              onChange={setProjKind}
              options={[
                { label: "全部业务类型", value: "all" },
                ...Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label })),
              ]}
            />
            <Select
              style={{ width: 150 }}
              value={projOwner}
              onChange={setProjOwner}
              options={[
                { label: "全部创建人", value: "all" },
                ...(users.data ?? []).map((u) => ({ label: u.display_name, value: u.id })),
              ]}
            />
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="搜索项目名或创建人"
              style={{ width: 220 }}
              value={projKeyword}
              onChange={(e) => setProjKeyword(e.target.value)}
            />
            <Space size={6}>
              <Text type="secondary">仅看异常</Text>
              <Switch checked={projOnlyIssues} onChange={setProjOnlyIssues} />
            </Space>
          </Space>

          <Table<AdminProjectRow>
            rowKey={(row) => `${row.kind}:${row.id}`}
            size="middle"
            loading={projects.isLoading}
            dataSource={filteredProjects}
            pagination={{ pageSize: 12 }}
            scroll={{ x: 960 }}
            columns={[
              {
                title: "项目名称",
                key: "name",
                render: (_, row) => (
                  <div>
                    <Text strong>{row.name}</Text>
                    {row.description && (
                      <div>
                        <Text type="secondary" ellipsis style={{ maxWidth: 280, fontSize: 12 }}>
                          {row.description}
                        </Text>
                      </div>
                    )}
                  </div>
                ),
              },
              {
                title: "业务 / 文档",
                key: "kind",
                width: 170,
                render: (_, row) => (
                  <Space size={4}>
                    <Tag>{row.business_label}</Tag>
                    <Tag color={row.doc_label === "测试报告" ? "green" : "cyan"}>{row.doc_label}</Tag>
                  </Space>
                ),
              },
              { title: "创建人", dataIndex: "owner_name", width: 100 },
              {
                title: "当前阶段",
                key: "stage",
                width: 130,
                render: (_, row) => renderStageTag(row),
              },
              {
                title: "最后更新",
                dataIndex: "updated_at",
                width: 155,
                render: (v: string) => <Text type="secondary">{formatLocalDateTime(v)}</Text>,
              },
              {
                title: "只读排障下载",
                key: "download",
                width: 170,
                render: (_, row) => (
                  <Space size={6}>
                    {row.source_file && (
                      <Tooltip title={`下载原始 Excel：${row.source_file.original_filename}（写审计日志）`}>
                        <Button
                          size="small"
                          icon={<FileExcelOutlined />}
                          href={`/api/admin/source-files/${row.kind}/${row.source_file.id}/download`}
                        >
                          Excel
                        </Button>
                      </Tooltip>
                    )}
                    {row.latest_document && (
                      <Tooltip title="下载最新生成的 Word（写审计日志）">
                        <Button
                          size="small"
                          icon={<FileWordOutlined />}
                          href={`/api/admin/documents/${row.kind}/${row.latest_document.id}/download`}
                        >
                          Word
                        </Button>
                      </Tooltip>
                    )}
                    {!row.source_file && !row.latest_document && <Text type="secondary">—</Text>}
                  </Space>
                ),
              },
            ]}
          />
        </Card>
      )}

      {tab === "feedbacks" && (
        <Card className="workspace-card" bordered={false}>
          <div className="section-heading">
            <div>
              <Title level={4}>用户问题反馈与整改闭环</Title>
              <Text type="secondary">用户在系统任意页面提交的反馈会自动附带所在项目上下文，处理后用户可在「我的反馈」看到回复</Text>
            </div>
            <Segmented
              value={feedbackStatus}
              onChange={(v) => setFeedbackStatus(String(v))}
              options={[
                { label: "待处理", value: "open" },
                { label: "已处理", value: "resolved" },
                { label: "全部", value: "all" },
              ]}
            />
          </div>
          <List
            loading={feedbacks.isLoading}
            dataSource={feedbacks.data ?? []}
            locale={{ emptyText: <Empty description="暂无该状态的反馈" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
            renderItem={(item) => {
              const draft = noteDrafts[item.id] ?? item.admin_note ?? "";
              return (
                <List.Item>
                  <div className="admin-feedback-card">
                    <div className="feedback-item-head">
                      <Space wrap size={6}>
                        <Avatar size="small" style={{ background: "#0f766e" }}>
                          {item.user_name.slice(0, 1)}
                        </Avatar>
                        <Text strong>{item.user_name}</Text>
                        <Tag>{CATEGORY_LABELS[item.category] || item.category}</Tag>
                        {item.status === "resolved" ? (
                          <Tag icon={<CheckCircleOutlined />} color="success">
                            已处理
                          </Tag>
                        ) : (
                          <Tag icon={<ClockCircleOutlined />} color="processing">
                            待处理
                          </Tag>
                        )}
                        {item.context_kind && (
                          <Tag color="blue">
                            {KIND_LABELS[item.context_kind] || item.context_kind}
                            {item.context_project_name ? ` · ${item.context_project_name}` : ""}
                          </Tag>
                        )}
                      </Space>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {formatLocalDateTime(item.created_at)}
                      </Text>
                    </div>
                    <Paragraph style={{ margin: "10px 0 12px", whiteSpace: "pre-wrap" }}>{item.content}</Paragraph>
                    <div className="admin-feedback-actions">
                      <Input
                        placeholder="写一条整改说明或回复给用户（可选）"
                        value={draft}
                        onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [item.id]: e.target.value }))}
                      />
                      {item.status === "open" ? (
                        <Button
                          type="primary"
                          icon={<CheckCircleOutlined />}
                          loading={updateFeedback.isPending}
                          onClick={() => updateFeedback.mutate({ id: item.id, status: "resolved", admin_note: draft })}
                        >
                          标记已处理
                        </Button>
                      ) : (
                        <Space>
                          <Button
                            loading={updateFeedback.isPending}
                            onClick={() => updateFeedback.mutate({ id: item.id, admin_note: draft })}
                          >
                            保存回复
                          </Button>
                          <Button
                            loading={updateFeedback.isPending}
                            onClick={() => updateFeedback.mutate({ id: item.id, status: "open", admin_note: draft })}
                          >
                            重新打开
                          </Button>
                        </Space>
                      )}
                    </div>
                  </div>
                </List.Item>
              );
            }}
          />
        </Card>
      )}

      {tab === "users" && (
        <Row gutter={[20, 20]}>
          <Col xs={24} lg={16}>
            <Card className="workspace-card" bordered={false}>
              <div className="section-heading">
                <div>
                  <Title level={4}>账号与活跃情况</Title>
                  <Text type="secondary">管理角色权限与启用状态，同时查看每位成员的项目数与最近活跃时间</Text>
                </div>
              </div>
              <List
                loading={users.isLoading}
                dataSource={users.data ?? []}
                renderItem={(item) => {
                  const self = item.id === currentUserId;
                  return (
                    <List.Item
                      actions={[
                        <Space key="controls" size="small">
                          <Select
                            size="small"
                            value={item.role}
                            disabled={self || updateUser.isPending}
                            style={{ width: 92 }}
                            options={[
                              { value: "user", label: "普通用户" },
                              { value: "admin", label: "管理员" },
                            ]}
                            onChange={(role) => updateUser.mutate({ id: item.id, role })}
                          />
                          <Switch
                            size="small"
                            checked={item.is_active}
                            disabled={self || updateUser.isPending}
                            checkedChildren="启用"
                            unCheckedChildren="停用"
                            onChange={(is_active) => updateUser.mutate({ id: item.id, is_active })}
                          />
                        </Space>,
                      ]}
                    >
                      <List.Item.Meta
                        avatar={<Avatar style={{ background: "#0f766e" }}>{item.display_name.slice(0, 1)}</Avatar>}
                        title={
                          <Space size={6} wrap>
                            <span>{item.display_name}</span>
                            {item.providers.map((provider) => (
                              <Tag key={provider} color={provider === "feishu" ? "blue" : "default"}>
                                {provider === "feishu" ? "正泰飞讯" : "本地"}
                              </Tag>
                            ))}
                          </Space>
                        }
                        description={
                          <Space size={12} wrap style={{ fontSize: 12 }}>
                            <span>{item.username ?? "正泰飞讯账号"}</span>
                            <span>项目 {item.project_count ?? 0}</span>
                            <span>已生成 {item.generated_count ?? 0}</span>
                            <span>
                              最近活跃：{item.last_active_at ? formatLocalDateTime(item.last_active_at) : "暂无记录"}
                            </span>
                          </Space>
                        }
                      />
                    </List.Item>
                  );
                }}
              />
            </Card>
          </Col>
          <Col xs={24} lg={8}>
            <Card className="workspace-card" bordered={false}>
              <div className="section-heading">
                <div>
                  <Title level={4}>创建本地账号</Title>
                  <Text type="secondary">仅用于无法扫码的特殊或测试账号</Text>
                </div>
              </div>
              <Form form={userForm} layout="vertical" onFinish={(values) => createUser.mutate(values)}>
                <Form.Item name="username" label="用户名" rules={[{ required: true }]}>
                  <Input />
                </Form.Item>
                <Form.Item name="display_name" label="显示名" rules={[{ required: true }]}>
                  <Input />
                </Form.Item>
                <Form.Item name="password" label="初始密码（至少 10 位）" rules={[{ required: true, min: 10 }]}>
                  <Input.Password />
                </Form.Item>
                <Button type="primary" htmlType="submit" loading={createUser.isPending} block>
                  创建账号
                </Button>
              </Form>
            </Card>
          </Col>
        </Row>
      )}
    </main>
  );
}
