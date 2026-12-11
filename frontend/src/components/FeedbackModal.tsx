import { CheckCircleOutlined, ClockCircleOutlined, MessageOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App as AntApp, Button, Empty, Form, Input, List, Modal, Segmented, Space, Tag, Typography } from "antd";
import { useEffect, useState } from "react";
import { api } from "../api";
import { formatLocalDateTime } from "../time";

const { Text, Paragraph } = Typography;

export type FeedbackContext = {
  kind: string;
  projectId?: string;
  projectName?: string;
  step?: string;
};

type MyFeedback = {
  id: string;
  category: string;
  content: string;
  context_kind: string;
  context_project_name: string;
  status: "open" | "resolved";
  admin_note: string;
  created_at: string;
  resolved_at: string | null;
};

const CATEGORY_OPTIONS = [
  { value: "bug", label: "报错 / 故障" },
  { value: "template", label: "模板 / 排版" },
  { value: "suggestion", label: "体验建议" },
  { value: "other", label: "其他" },
];

const CATEGORY_LABELS: Record<string, string> = {
  bug: "报错 / 故障",
  template: "模板 / 排版",
  suggestion: "体验建议",
  other: "其他",
};

const KIND_LABELS: Record<string, string> = {
  list: "项目列表",
  admin: "管理中心",
  cabinet: "工商业柜 · 测试报告",
  "cabinet-plan": "工商业柜 · 测试方案",
  boost: "升压一体机 · 测试方案",
  aio: "All in One · 测试方案",
  "battery-box": "电池箱 · 测试方案",
};

export default function FeedbackModal({
  open,
  initialTab = "submit",
  context,
  onClose,
}: {
  open: boolean;
  initialTab?: "submit" | "mine";
  context: FeedbackContext;
  onClose: () => void;
}) {
  const { message } = AntApp.useApp();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"submit" | "mine">(initialTab);
  const [form] = Form.useForm();

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  const mine = useQuery({
    queryKey: ["my-feedbacks"],
    queryFn: () => api<MyFeedback[]>("/api/feedback/mine"),
    enabled: open && tab === "mine",
  });

  const submit = useMutation({
    mutationFn: (values: { category: string; content: string }) =>
      api("/api/feedback", {
        method: "POST",
        body: JSON.stringify({
          category: values.category,
          content: values.content,
          context_kind: context.kind || "",
          context_project_id: context.projectId || "",
          context_project_name: context.projectName || "",
          context_step: context.step || "",
        }),
      }),
    onSuccess: () => {
      form.resetFields();
      queryClient.invalidateQueries({ queryKey: ["my-feedbacks"] });
      queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
      queryClient.invalidateQueries({ queryKey: ["admin-feedbacks"] });
      message.success("反馈已提交，管理员将在管理中心看到并跟进");
      onClose();
    },
    onError: (err) => message.error(err.message),
  });

  const contextLabel = [
    KIND_LABELS[context.kind] || context.kind,
    context.projectName ? `项目：${context.projectName}` : "",
    context.step ? `步骤：${context.step}` : "",
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <Modal
      title={
        <Space size={8}>
          <MessageOutlined />
          <span>问题反馈与建议</span>
        </Space>
      }
      open={open}
      onCancel={onClose}
      footer={null}
      width={560}
      destroyOnHidden
    >
      <div style={{ marginBottom: 16 }}>
        <Segmented
          block
          value={tab}
          onChange={(v) => setTab(v as "submit" | "mine")}
          options={[
            { label: "提交新反馈", value: "submit" },
            { label: "我的反馈记录", value: "mine" },
          ]}
        />
      </div>

      {tab === "submit" ? (
        <>
          {contextLabel && (
            <div className="feedback-context-chip">
              <Text type="secondary">自动附带当前位置：</Text>
              <Text strong>{contextLabel}</Text>
            </div>
          )}
          <Form
            form={form}
            layout="vertical"
            initialValues={{ category: "bug" }}
            onFinish={(values) => submit.mutate(values)}
          >
            <Form.Item name="category" label="问题类型" rules={[{ required: true }]}>
              <Segmented block options={CATEGORY_OPTIONS} />
            </Form.Item>
            <Form.Item
              name="content"
              label="具体描述"
              rules={[{ required: true, message: "请简单描述遇到的问题或建议" }]}
            >
              <Input.TextArea
                rows={4}
                maxLength={2000}
                showCount
                placeholder="例如：上传模板时某工作表报错、生成的 Word 某章节排版异常，或希望补充某项功能……"
              />
            </Form.Item>
            <Button type="primary" htmlType="submit" loading={submit.isPending} block size="large">
              提交反馈
            </Button>
          </Form>
        </>
      ) : (
        <List
          loading={mine.isLoading}
          dataSource={mine.data ?? []}
          locale={{ emptyText: <Empty description="暂未提交过反馈" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          renderItem={(item) => (
            <List.Item>
              <div style={{ width: "100%" }}>
                <div className="feedback-item-head">
                  <Space size={6}>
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
                  </Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {formatLocalDateTime(item.created_at)}
                  </Text>
                </div>
                <Paragraph style={{ margin: "8px 0 6px", whiteSpace: "pre-wrap" }}>{item.content}</Paragraph>
                {item.admin_note && (
                  <div className="feedback-admin-reply">
                    <Text strong>管理员回复：</Text>
                    <Text>{item.admin_note}</Text>
                  </div>
                )}
              </div>
            </List.Item>
          )}
        />
      )}
    </Modal>
  );
}
