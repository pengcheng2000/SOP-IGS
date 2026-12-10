import {
  ArrowDownOutlined,
  ArrowRightOutlined,
  ArrowUpOutlined,
  CloseOutlined,
  CloudUploadOutlined,
  DeleteOutlined,
  DownOutlined,
  EditOutlined,
  FilterOutlined,
  PlusOutlined,
  UpOutlined
} from "@ant-design/icons";
import { DndContext, PointerSensor, useDroppable, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { SortableContext, arrayMove, rectSortingStrategy } from "@dnd-kit/sortable";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App as AntApp, Button, Card, Empty, Input, Modal, Progress, Space, Tag, Typography } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, uploadWithProgress } from "../../api";
import type { Photo, PhotoGroup, Project, TreeItem } from "../../types";
import SortablePhoto from "./SortablePhoto";

const { Title, Text } = Typography;

let uploadSeq = 0;

type UploadProgress = {
  id: string;
  name: string;
  percent: number;
  stage: "uploading" | "processing" | "failed";
  error?: string;
};

const requirementLabels = {
  required: { color: "error", text: "必填" },
  recommended: { color: "warning", text: "推荐" },
  optional: { color: "default", text: "可选" }
} as const;

function ResultNoteBox({ projectId, itemId, saved }: { projectId: string; itemId: string; saved: string }) {
  const { message } = AntApp.useApp();
  const queryClient = useQueryClient();
  const [value, setValue] = useState(saved);
  const [state, setState] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const lastSaved = useRef(saved);
  const latest = useRef(saved);
  const timer = useRef<number>(undefined);

  async function save() {
    window.clearTimeout(timer.current);
    const note = latest.current;
    if (note === lastSaved.current) return;
    setState("saving");
    try {
      const result = await api<{ note: string }>(`/api/projects/${projectId}/test-items/${itemId}/result-note`, {
        method: "PUT",
        body: JSON.stringify({ note })
      });
      lastSaved.current = note;
      setState(latest.current === note ? "saved" : "idle");
      queryClient.setQueryData<Record<string, string>>(["test-result-notes", projectId], (current) => ({ ...current, [itemId]: result.note }));
    } catch (error) {
      setState("failed");
      message.error(error instanceof Error ? `测试结果保存失败：${error.message}` : "测试结果保存失败");
    }
  }
  const flush = useRef(save);
  flush.current = save;
  // Persist a pending edit when the user leaves the step before the debounce fires.
  useEffect(() => () => { void flush.current(); }, []);

  return (
    <div className="result-note">
      <div className="result-note-head">
        <Text strong>测试结果描述</Text>
        <Text type={state === "failed" ? "danger" : "secondary"}>
          {state === "saving" ? "保存中…" : state === "saved" ? "已保存" : state === "failed" ? "保存失败，请重试" : "选填，将写入 Word 的该测试项下"}
        </Text>
      </div>
      <Input.TextArea
        value={value}
        maxLength={5000}
        showCount
        autoSize={{ minRows: 3, maxRows: 12 }}
        placeholder="描述该测试项的测试结果，例如：测试过程、现象、数据结论（可换行分段）"
        onChange={(event) => {
          setValue(event.target.value);
          latest.current = event.target.value;
          setState("idle");
          window.clearTimeout(timer.current);
          timer.current = window.setTimeout(() => void flush.current(), 800);
        }}
        onBlur={() => void save()}
      />
    </div>
  );
}

function PhotoGroupCard({
  group,
  photos,
  uploads,
  onFiles,
  onCaption,
  onDeletePhoto,
  onDismissUpload,
  onRename,
  onDeleteGroup,
  onMoveGroup
}: {
  group: PhotoGroup;
  photos: Photo[];
  uploads: UploadProgress[];
  onFiles: (files: File[]) => void;
  onCaption: (photo: Photo, value: string) => void;
  onDeletePhoto: (photo: Photo) => void;
  onDismissUpload: (uploadId: string) => void;
  onRename: () => void;
  onDeleteGroup: () => void;
  onMoveGroup: (direction: -1 | 1) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const { setNodeRef, isOver } = useDroppable({ id: group.id });
  const requirement = requirementLabels[group.requiredness];
  return (
    <div ref={setNodeRef} className={`photo-group-card ${isOver ? "drop-target" : ""}`}>
      <div className="photo-group-head">
        <div>
          <Space wrap>
            <Title level={5}>{group.title}</Title>
            <Tag color={requirement.color}>{requirement.text}{group.min_photos ? ` ≥ ${group.min_photos} 张` : ""}</Tag>
            <Tag>{group.source === "template" ? "模板分组" : "自定义"}</Tag>
          </Space>
          {group.hint && <Text type="secondary">{group.hint}</Text>}
        </div>
        {group.source === "custom" && (
          <Space>
            <Button type="text" icon={<ArrowUpOutlined />} aria-label="分组上移" onClick={() => onMoveGroup(-1)} />
            <Button type="text" icon={<ArrowDownOutlined />} aria-label="分组下移" onClick={() => onMoveGroup(1)} />
            <Button type="text" icon={<EditOutlined />} onClick={onRename}>重命名</Button>
            <Button type="text" danger icon={<DeleteOutlined />} onClick={onDeleteGroup}>删除分组</Button>
          </Space>
        )}
      </div>
      <div
        className="photo-dropzone"
        onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; }}
        onDrop={(event) => {
          event.preventDefault();
          onFiles([...event.dataTransfer.files]);
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") inputRef.current?.click(); }}
      >
        <CloudUploadOutlined />
        <div><Text strong>拖拽照片到此处，或点击选择</Text><br /><Text type="secondary">JPG、PNG、HEIC；每张最大 30 MB</Text></div>
        <input
          ref={inputRef}
          hidden
          type="file"
          multiple
          accept="image/jpeg,image/png,image/heic,image/heif,.heic,.heif"
          onChange={(event) => {
            onFiles([...(event.target.files ?? [])]);
            event.currentTarget.value = "";
          }}
        />
      </div>
      {uploads.map((upload) => (
        <div className="upload-progress" key={upload.id}>
          <div>
            <Text>{upload.name}</Text>
            <Space size={6}>
              <Text type={upload.stage === "failed" ? "danger" : "secondary"}>{upload.stage === "uploading" ? "上传中" : upload.stage === "processing" ? "服务器正在解析、旋转和压缩" : upload.error}</Text>
              {upload.stage === "failed" && <Button type="text" size="small" icon={<CloseOutlined />} aria-label="关闭失败提示" onClick={() => onDismissUpload(upload.id)} />}
            </Space>
          </div>
          <Progress percent={upload.percent} status={upload.stage === "failed" ? "exception" : upload.stage === "processing" ? "active" : "normal"} size="small" />
        </div>
      ))}
      {photos.length ? (
        <SortableContext items={photos.map((photo) => photo.id)} strategy={rectSortingStrategy}>
          <div className="photo-grid">
            {photos.map((photo) => (
              <SortablePhoto
                key={photo.id}
                photo={photo}
                onCaption={(value) => onCaption(photo, value)}
                onDelete={() => onDeletePhoto(photo)}
              />
            ))}
          </div>
        </SortableContext>
      ) : <div className="photo-group-empty">当前分组还没有照片</div>}
    </div>
  );
}

export default function PhotoWorkspace({
  project,
  leafItems,
  onNext,
  onGoTests
}: {
  project: Project;
  leafItems: TreeItem[];
  onNext?: () => void;
  onGoTests?: () => void;
}) {
  const { message, modal } = AntApp.useApp();
  const queryClient = useQueryClient();
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }));
  const [uploads, setUploads] = useState<Record<string, UploadProgress>>({});
  const [groupDialog, setGroupDialog] = useState<{ testItemId: string; group?: PhotoGroup }>();
  const [groupTitle, setGroupTitle] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(() => new Set());
  const groupsQuery = useQuery({
    queryKey: ["photo-groups", project.id],
    queryFn: () => api<PhotoGroup[]>(`/api/projects/${project.id}/photo-groups`)
  });
  const photosQuery = useQuery({
    queryKey: ["photos", project.id],
    queryFn: () => api<Photo[]>(`/api/projects/${project.id}/photos`)
  });
  const notesQuery = useQuery({
    queryKey: ["test-result-notes", project.id],
    queryFn: () => api<Record<string, string>>(`/api/projects/${project.id}/test-result-notes`)
  });
  const groups = groupsQuery.data ?? [];
  const photos = photosQuery.data ?? [];
  const photosByGroup = useMemo(() => {
    const result = new Map<string, Photo[]>();
    photos.forEach((photo) => result.set(photo.photo_group_id, [...(result.get(photo.photo_group_id) ?? []), photo]));
    result.forEach((items) => items.sort((left, right) => left.sort_order - right.sort_order));
    return result;
  }, [photos]);
  const groupById = useMemo(() => new Map(groups.map((group) => [group.id, group])), [groups]);
  const photoById = useMemo(() => new Map(photos.map((photo) => [photo.id, photo])), [photos]);

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["photo-groups", project.id] }),
      queryClient.invalidateQueries({ queryKey: ["photos", project.id] }),
      queryClient.invalidateQueries({ queryKey: ["preflight", project.id] })
    ]);
  }

  async function uploadOne(group: PhotoGroup, file: File) {
    // crypto.randomUUID() needs a secure context, so it is unavailable on plain-HTTP intranet addresses.
    const id = `${group.id}:${file.name}:${file.lastModified}:${uploadSeq++}`;
    try {
      setUploads((current) => ({ ...current, [id]: { id, name: file.name, percent: 0, stage: "uploading" } }));
      const data = new FormData();
      data.set("photo_group_id", group.id);
      data.append("files", file);
      const result = await uploadWithProgress<Photo[]>(
        `/api/projects/${project.id}/photos`,
        data,
        (percent, stage) => setUploads((current) => ({ ...current, [id]: { ...current[id], percent, stage } }))
      );
      const failure = result.find((photo) => photo.status === "failed");
      if (failure) throw new Error(failure.error_detail || failure.error_code || "图片处理失败");
      setUploads((current) => { const next = { ...current }; delete next[id]; return next; });
    } catch (error) {
      const reason = error instanceof Error ? error.message : "上传失败";
      setUploads((current) => ({ ...current, [id]: { id, name: file.name, percent: 100, stage: "failed", error: `上传失败：${reason}` } }));
    }
  }

  async function uploadFiles(group: PhotoGroup, files: File[]) {
    if (!files.length) return;
    let cursor = 0;
    const workers = Array.from({ length: Math.min(3, files.length) }, async () => {
      while (cursor < files.length) {
        const file = files[cursor++];
        await uploadOne(group, file);
      }
    });
    await Promise.all(workers);
    try {
      await refresh();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "刷新照片列表失败");
    }
  }

  async function dragEnd(event: DragEndEvent) {
    if (!event.over || event.active.id === event.over.id) return;
    const active = photoById.get(String(event.active.id));
    if (!active) return;
    const overPhoto = photoById.get(String(event.over.id));
    const targetGroupId = overPhoto?.photo_group_id ?? (groupById.has(String(event.over.id)) ? String(event.over.id) : undefined);
    if (!targetGroupId) return;
    if (targetGroupId !== active.photo_group_id) {
      try {
        await api(`/api/photos/${active.id}`, { method: "PATCH", body: JSON.stringify({ photo_group_id: targetGroupId }) });
        await refresh();
      } catch (error) { message.error(error instanceof Error ? error.message : "移动失败"); }
      return;
    }
    const items = photosByGroup.get(active.photo_group_id) ?? [];
    const oldIndex = items.findIndex((item) => item.id === active.id);
    const newIndex = items.findIndex((item) => item.id === String(event.over?.id));
    if (oldIndex < 0 || newIndex < 0) return;
    const next = arrayMove(items, oldIndex, newIndex);
    try {
      await api(`/api/photo-groups/${active.photo_group_id}/order`, { method: "PUT", body: JSON.stringify({ photo_ids: next.map((item) => item.id) }) });
      await refresh();
    } catch (error) { message.error(error instanceof Error ? error.message : "排序失败"); }
  }

  async function updateCaption(photo: Photo, value: string) {
    if (value === photo.caption) return;
    await api(`/api/photos/${photo.id}`, { method: "PATCH", body: JSON.stringify({ caption: value }) });
    queryClient.invalidateQueries({ queryKey: ["photos", project.id] });
  }

  async function deletePhoto(photo: Photo) {
    await api(`/api/photos/${photo.id}`, { method: "DELETE" });
    await refresh();
  }

  const saveGroup = useMutation({
    mutationFn: () => groupDialog?.group
      ? api(`/api/photo-groups/${groupDialog.group.id}`, { method: "PATCH", body: JSON.stringify({ title: groupTitle }) })
      : api(`/api/projects/${project.id}/photo-groups`, { method: "POST", body: JSON.stringify({ test_item_id: groupDialog?.testItemId, title: groupTitle }) }),
    onSuccess: async () => { setGroupDialog(undefined); setGroupTitle(""); await refresh(); },
    onError: (error) => message.error(error.message)
  });

  function deleteGroup(group: PhotoGroup) {
    modal.confirm({
      title: `删除分组“${group.title}”？`,
      content: "只有空的自定义分组可以删除。",
      okButtonProps: { danger: true },
      onOk: async () => {
        await api(`/api/photo-groups/${group.id}`, { method: "DELETE" });
        await refresh();
      }
    });
  }

  async function moveGroup(itemGroups: PhotoGroup[], group: PhotoGroup, direction: -1 | 1) {
    const custom = itemGroups.filter((item) => item.source === "custom");
    const index = custom.findIndex((item) => item.id === group.id);
    const target = index + direction;
    if (index < 0 || target < 0 || target >= custom.length) return;
    const reordered = arrayMove(custom, index, target);
    try {
      await api(`/api/projects/${project.id}/photo-groups/order`, {
        method: "PUT",
        body: JSON.stringify({ photo_group_ids: reordered.map((item) => item.id) })
      });
      await refresh();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "分组排序失败");
    }
  }

  function dismissUpload(uploadId: string) {
    setUploads((current) => {
      const next = { ...current };
      delete next[uploadId];
      return next;
    });
  }

  function toggleCollapse(sectionId: string) {
    setCollapsedIds((current) => {
      const next = new Set(current);
      if (next.has(sectionId)) next.delete(sectionId);
      else next.add(sectionId);
      return next;
    });
  }

  const sectionStats = useMemo(() => {
    function summarize(sectionGroups: PhotoGroup[]) {
      let photoCount = 0;
      let missingRequired = 0;
      let missingRecommended = 0;
      for (const group of sectionGroups) {
        const count = (photosByGroup.get(group.id) ?? []).filter((p) => p.status !== "failed").length;
        photoCount += count;
        if (group.requiredness === "required" && count < group.min_photos) missingRequired += 1;
        else if (group.requiredness === "recommended" && count < Math.max(1, group.min_photos)) missingRecommended += 1;
      }
      return { photoCount, missingRequired, missingRecommended };
    }

    const sampleGroups = groups.filter((group) => group.scope === "sample").sort((a, b) => a.sort_order - b.sort_order);
    const items = [
      { id: "sample", label: "4.3 样品照片", groups: sampleGroups, ...summarize(sampleGroups) },
      ...leafItems.map((item) => {
        const itemGroups = groups
          .filter((group) => group.test_item_id === item.id)
          .sort((left, right) => (left.source === right.source ? left.sort_order - right.sort_order : left.source === "template" ? -1 : 1));
        const num = project.display_numbers[item.id];
        return { id: item.id, label: num ? `${num} ${item.title}` : item.title, groups: itemGroups, ...summarize(itemGroups) };
      })
    ];
    const totalPhotos = items.reduce((sum, item) => sum + item.photoCount, 0);
    const totalMissingRequired = items.reduce((sum, item) => sum + item.missingRequired, 0);
    const totalMissingRecommended = items.reduce((sum, item) => sum + item.missingRecommended, 0);
    return { items, totalPhotos, totalMissingRequired, totalMissingRecommended };
  }, [groups, leafItems, photosByGroup, project.display_numbers]);

  const allSectionIds = sectionStats.items.map((item) => item.id);
  const allCollapsed = allSectionIds.length > 0 && collapsedIds.size >= allSectionIds.length;

  function jumpToSection(sectionId: string) {
    if (onlyMissing) {
      const target = sectionStats.items.find((item) => item.id === sectionId);
      if (target && target.missingRequired === 0 && target.missingRecommended === 0) setOnlyMissing(false);
    }
    setCollapsedIds((current) => {
      if (!current.has(sectionId)) return current;
      const next = new Set(current);
      next.delete(sectionId);
      return next;
    });
    window.setTimeout(() => {
      document.getElementById(`photo-section-${sectionId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 30);
  }

  const visibleSections = onlyMissing
    ? sectionStats.items.filter((item) => item.missingRequired > 0 || item.missingRecommended > 0)
    : sectionStats.items;

  return (
    <DndContext sensors={sensors} onDragEnd={dragEnd}>
      <div className="photo-sections">
        <Card className="workspace-card photo-overview" bordered={false}>
          <div className="photo-overview-head">
            <Space wrap size={8}>
              <Tag color="geekblue">共 {sectionStats.totalPhotos} 张照片</Tag>
              {sectionStats.totalMissingRequired > 0 ? (
                <Tag color="error">必填缺项 {sectionStats.totalMissingRequired} 组</Tag>
              ) : (
                <Tag color="success">必填照片已齐</Tag>
              )}
              {sectionStats.totalMissingRecommended > 0 ? (
                <Tag color="warning">推荐缺项 {sectionStats.totalMissingRecommended} 组</Tag>
              ) : (
                <Tag color="success">推荐照片已齐</Tag>
              )}
            </Space>
            <Space wrap size={8}>
              <Button
                size="small"
                type={onlyMissing ? "primary" : "default"}
                ghost={onlyMissing}
                icon={<FilterOutlined />}
                onClick={() => setOnlyMissing((v) => !v)}
              >
                {onlyMissing ? "显示全部章节" : "仅看缺图章节"}
              </Button>
              <Button
                size="small"
                type="text"
                onClick={() => setCollapsedIds(allCollapsed ? new Set() : new Set(allSectionIds))}
              >
                {allCollapsed ? "全部展开" : "全部收起"}
              </Button>
              {onNext && (
                <Button type="primary" size="small" onClick={onNext}>
                  下一步：生成文档 <ArrowRightOutlined />
                </Button>
              )}
            </Space>
          </div>
          {sectionStats.items.length > 1 && (
            <div className="photo-jump-list" aria-label="章节快速跳转">
              {sectionStats.items.map((sec) => {
                const dotClass = sec.missingRequired > 0 ? "is-required" : sec.missingRecommended > 0 ? "is-recommended" : "is-ok";
                return (
                  <button key={sec.id} type="button" className="photo-jump-chip" onClick={() => jumpToSection(sec.id)}>
                    <span className={`photo-jump-dot ${dotClass}`} />
                    <span>{sec.label}</span>
                    <Text type="secondary">({sec.photoCount})</Text>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {visibleSections.length === 0 && onlyMissing && (
          <Card className="workspace-card" bordered={false}>
            <Empty description="当前所有必填与推荐照片分组均已满足要求">
              <Space>
                <Button onClick={() => setOnlyMissing(false)}>查看全部章节</Button>
                {onNext && <Button type="primary" onClick={onNext}>前往生成文档 <ArrowRightOutlined /></Button>}
              </Space>
            </Empty>
          </Card>
        )}

        {visibleSections.map((sec) => {
          const isSample = sec.id === "sample";
          const collapsed = collapsedIds.has(sec.id);
          return (
            <Card
              id={`photo-section-${sec.id}`}
              className={`workspace-card photo-section ${collapsed ? "is-collapsed" : ""}`}
              bordered={false}
              key={sec.id}
            >
              <div className="section-heading">
                <div>
                  <Space wrap size={8}>
                    <Title level={4}>{sec.label}</Title>
                    <Tag>{sec.photoCount} 张</Tag>
                    {sec.missingRequired > 0 && <Tag color="error">缺必填 {sec.missingRequired}</Tag>}
                    {sec.missingRecommended > 0 && <Tag color="warning">缺推荐 {sec.missingRecommended}</Tag>}
                  </Space>
                  <div>
                    <Text type="secondary">
                      {isSample ? "建议包含正面关门、正面开门和两张对角 45° 照片。缺图确认后仍可生成。" : "照片按分组分别排版，不会跨分类混排。"}
                    </Text>
                  </div>
                </div>
                <Space>
                  {!isSample && (
                    <Button icon={<PlusOutlined />} onClick={() => { setGroupDialog({ testItemId: sec.id }); setGroupTitle(""); }}>新增自定义分组</Button>
                  )}
                  <Button type="text" icon={collapsed ? <DownOutlined /> : <UpOutlined />} onClick={() => toggleCollapse(sec.id)}>
                    {collapsed ? "展开" : "收起"}
                  </Button>
                </Space>
              </div>
              {!collapsed && (
                <>
                  <div className="photo-groups">
                    {sec.groups.map((group) => (
                      <PhotoGroupCard
                        key={group.id}
                        group={group}
                        photos={photosByGroup.get(group.id) ?? []}
                        uploads={Object.values(uploads).filter((upload) => upload.id.startsWith(`${group.id}:`))}
                        onFiles={(files) => uploadFiles(group, files)}
                        onCaption={updateCaption}
                        onDeletePhoto={deletePhoto}
                        onDismissUpload={dismissUpload}
                        onRename={() => { if (!isSample) { setGroupDialog({ testItemId: sec.id, group }); setGroupTitle(group.title); } }}
                        onDeleteGroup={() => { if (!isSample) deleteGroup(group); }}
                        onMoveGroup={(direction) => { if (!isSample) void moveGroup(sec.groups, group, direction); }}
                      />
                    ))}
                  </div>
                  {!isSample && notesQuery.isSuccess && (
                    <ResultNoteBox projectId={project.id} itemId={sec.id} saved={notesQuery.data[sec.id] ?? ""} />
                  )}
                </>
              )}
            </Card>
          );
        })}

        {!leafItems.length && (
          <Empty description="请先选择测试项目">
            {onGoTests && <Button type="primary" onClick={onGoTests}>前往选择测试项目</Button>}
          </Empty>
        )}
      </div>
      <Modal
        title={groupDialog?.group ? "重命名自定义分组" : "新增自定义分组"}
        open={Boolean(groupDialog)}
        onCancel={() => setGroupDialog(undefined)}
        onOk={() => saveGroup.mutate()}
        confirmLoading={saveGroup.isPending}
        okButtonProps={{ disabled: !groupTitle.trim() }}
      >
        <Input value={groupTitle} maxLength={100} placeholder="例如：测试后状态" onChange={(event) => setGroupTitle(event.target.value)} />
      </Modal>
    </DndContext>
  );
}
