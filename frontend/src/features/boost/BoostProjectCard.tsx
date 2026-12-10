import { FileExcelOutlined } from "@ant-design/icons";
import { Card, Space, Tag, Typography } from "antd";
import ProjectDeleteButton from "../../components/ProjectDeleteButton";
import { formatLocalDateTime } from "../../time";
import type { BoostProject } from "./types";

const { Title, Paragraph } = Typography;

export default function BoostProjectCard({
  project,
  onOpen,
  onDeleted,
}: {
  project: BoostProject;
  onOpen: (project: BoostProject) => void;
  onDeleted: () => void;
}) {
  const source = project.source_file;
  return (
    <Card
      className="project-card"
      hoverable
      onClick={() => onOpen(project)}
      actions={[
        <ProjectDeleteButton
          key="delete"
          name={project.name}
          path={`/api/boost/projects/${project.id}`}
          onDeleted={onDeleted}
        />,
      ]}
    >
      <div className="project-card-head">
        <div className="project-icon">
          <FileExcelOutlined />
        </div>
        <Space size={4} wrap>
          <Tag color="purple">升压一体机</Tag>
          <Tag color="cyan">测试方案</Tag>
        </Space>
      </div>
      <Title level={4} className="project-card-title" ellipsis={{ rows: 2, tooltip: project.name }}>
        {project.name}
      </Title>
      <Paragraph className="project-card-desc" ellipsis={{ rows: 2 }}>
        {project.description || "上传升压一体机测试项分类表，一键生成测试方案"}
      </Paragraph>
      <div className="project-card-footer">
        <div className="project-stats">
          <span>
            <b>{source?.chapter_count ?? 0}</b> 章节
          </span>
          <span>
            <b>{source?.image_count ?? 0}</b> 图片
          </span>
          <span>{source ? (source.status === "parsed" ? "已解析" : "需修正 Excel") : "待上传 Excel"}</span>
        </div>
        <div className="project-updated">更新于 {formatLocalDateTime(project.updated_at)}</div>
      </div>
    </Card>
  );
}
