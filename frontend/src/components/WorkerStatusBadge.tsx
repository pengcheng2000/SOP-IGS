import { useQuery } from "@tanstack/react-query";
import { Tooltip } from "antd";
import { api } from "../api";
import { formatLocalDateTime } from "../time";

/** Quiet status indicator in the top header; stays subtle when healthy and highlights when offline. */
export default function WorkerStatusBadge() {
  const status = useQuery({
    queryKey: ["worker-status"],
    queryFn: () => api<{ online: boolean; last_seen: string | null }>("/api/worker/status"),
    refetchInterval: 10_000,
  });
  if (!status.isSuccess) return null;
  const online = status.data.online;
  const tip = online
    ? `Word 文档生成服务在线${status.data.last_seen ? `（最近心跳：${formatLocalDateTime(status.data.last_seen)}）` : ""}`
    : `Word Worker 离线，提交的生成任务将排队等待${status.data.last_seen ? `（最后心跳：${formatLocalDateTime(status.data.last_seen)}）` : ""}`;
  return (
    <Tooltip title={tip}>
      <span className={`worker-pill ${online ? "is-online" : "is-offline"}`} role="status">
        <span className="worker-pill-dot" aria-hidden="true" />
        <span className="worker-pill-label">{online ? "引擎正常" : "引擎离线"}</span>
      </span>
    </Tooltip>
  );
}
