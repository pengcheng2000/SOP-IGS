from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..boost.models import (
    BoostGeneratedDocument,
    BoostGenerationTask,
    BoostProject,
    BoostSourceFile,
)
from ..cabinet_plan.models import (
    CabinetPlanGeneratedDocument,
    CabinetPlanGenerationTask,
    CabinetPlanProject,
    CabinetPlanSourceFile,
)
from ..config import Settings, get_settings
from ..db import get_db
from ..models import (
    AuditEvent,
    AuthIdentity,
    DocumentGenerationTask,
    GeneratedDocument,
    LoginSession,
    Project,
    Template,
    User,
    UserFeedback,
)
from ..product_plan.models import (
    ProductPlanGeneratedDocument,
    ProductPlanGenerationTask,
    ProductPlanProject,
    ProductPlanSourceFile,
)
from ..schemas import AdminFeedbackUpdate, AdminUserCreate, AdminUserUpdate
from ..security import hash_password
from ..time_utils import as_utc, utc_iso
from .deps import current_user, require_csrf

router = APIRouter(prefix="/admin", tags=["admin"])

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

KIND_META: dict[str, tuple[str, str]] = {
    "cabinet": ("工商业柜", "测试报告"),
    "cabinet-plan": ("工商业柜", "测试方案"),
    "boost": ("升压一体机", "测试方案"),
    "aio": ("All in One", "测试方案"),
    "battery-box": ("电池箱", "测试方案"),
}


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可执行此操作")
    return user


def _user_map(db: Session) -> dict[str, User]:
    return {user.id: user for user in db.scalars(select(User)).all()}


def _issue_counts(issues: list | None) -> tuple[int, int]:
    errors = 0
    warnings = 0
    for item in issues or []:
        if not isinstance(item, dict):
            continue
        severity = item.get("severity")
        if severity == "error":
            errors += 1
        elif severity == "warning":
            warnings += 1
    return errors, warnings


def _duration_seconds(started_at: datetime | None, completed_at: datetime | None) -> int | None:
    s = as_utc(started_at)
    c = as_utc(completed_at)
    if s and c:
        return max(0, int((c - s).total_seconds()))
    return None


def _is_within(dt: datetime | None, cutoff: datetime) -> bool:
    normalized = as_utc(dt)
    return normalized is not None and normalized >= cutoff


def user_payload(
    user: User,
    identities: list[AuthIdentity],
    *,
    project_count: int = 0,
    generated_count: int = 0,
    last_active_at: datetime | None = None,
) -> dict:
    local = next((item for item in identities if item.provider == "local"), None)
    feishu = next((item for item in identities if item.provider == "feishu"), None)
    return {
        "id": user.id,
        "username": local.provider_user_id if local else None,
        "feishu_open_id": feishu.provider_user_id if feishu else None,
        "providers": sorted({item.provider for item in identities}),
        "display_name": user.display_name,
        "role": user.role,
        "is_active": user.is_active,
        "project_count": project_count,
        "generated_count": generated_count,
        "last_active_at": utc_iso(last_active_at),
    }


def _collect_user_stats(db: Session) -> tuple[dict[str, int], dict[str, int], dict[str, datetime]]:
    project_counts: dict[str, int] = {}
    generated_counts: dict[str, int] = {}
    last_active: dict[str, datetime] = {}

    def bump_active(uid: str | None, dt: datetime | None) -> None:
        normalized = as_utc(dt)
        if not uid or normalized is None:
            return
        prev = last_active.get(uid)
        if prev is None or normalized > prev:
            last_active[uid] = normalized

    project_owners: dict[tuple[str, str], str] = {}
    for proj in db.scalars(select(Project)).all():
        project_counts[proj.created_by] = project_counts.get(proj.created_by, 0) + 1
        project_owners[("cabinet", proj.id)] = proj.created_by
        bump_active(proj.created_by, proj.updated_at)
    for proj in db.scalars(select(CabinetPlanProject)).all():
        project_counts[proj.created_by] = project_counts.get(proj.created_by, 0) + 1
        project_owners[("cabinet-plan", proj.id)] = proj.created_by
        bump_active(proj.created_by, proj.updated_at)
    for proj in db.scalars(select(BoostProject)).all():
        project_counts[proj.created_by] = project_counts.get(proj.created_by, 0) + 1
        project_owners[("boost", proj.id)] = proj.created_by
        bump_active(proj.created_by, proj.updated_at)
    for proj in db.scalars(select(ProductPlanProject)).all():
        project_counts[proj.created_by] = project_counts.get(proj.created_by, 0) + 1
        project_owners[("product-plan", proj.id)] = proj.created_by
        bump_active(proj.created_by, proj.updated_at)

    for doc in db.scalars(select(GeneratedDocument)).all():
        owner = project_owners.get(("cabinet", doc.project_id))
        if owner:
            generated_counts[owner] = generated_counts.get(owner, 0) + 1
    for doc in db.scalars(select(CabinetPlanGeneratedDocument)).all():
        owner = project_owners.get(("cabinet-plan", doc.project_id))
        if owner:
            generated_counts[owner] = generated_counts.get(owner, 0) + 1
    for doc in db.scalars(select(BoostGeneratedDocument)).all():
        owner = project_owners.get(("boost", doc.project_id))
        if owner:
            generated_counts[owner] = generated_counts.get(owner, 0) + 1
    for doc in db.scalars(select(ProductPlanGeneratedDocument)).all():
        owner = project_owners.get(("product-plan", doc.project_id))
        if owner:
            generated_counts[owner] = generated_counts.get(owner, 0) + 1

    for ev in db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(500)).all():
        bump_active(ev.actor_user_id, ev.created_at)

    return project_counts, generated_counts, last_active


@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[dict]:
    del admin
    users = db.scalars(select(User).order_by(User.created_at)).all()
    identities: dict[str, list[AuthIdentity]] = {}
    for identity in db.scalars(select(AuthIdentity)).all():
        identities.setdefault(identity.user_id, []).append(identity)
    project_counts, generated_counts, last_active = _collect_user_stats(db)
    return [
        user_payload(
            user,
            identities.get(user.id, []),
            project_count=project_counts.get(user.id, 0),
            generated_count=generated_counts.get(user.id, 0),
            last_active_at=last_active.get(user.id),
        )
        for user in users
    ]


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_csrf),
) -> dict:
    if admin.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可执行此操作")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用户不存在")
    if user.id == admin.id and (payload.role == "user" or payload.is_active is False):
        raise HTTPException(status.HTTP_409_CONFLICT, "不能降级或停用当前登录的管理员账号")
    changes: dict = {}
    if payload.role is not None and payload.role != user.role:
        changes["role"] = payload.role
        user.role = payload.role
    if payload.is_active is not None and payload.is_active != user.is_active:
        changes["is_active"] = payload.is_active
        user.is_active = payload.is_active
        if not payload.is_active:
            now = datetime.now(UTC)
            for login_session in db.scalars(
                select(LoginSession).where(
                    LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None)
                )
            ):
                login_session.revoked_at = now
    if changes:
        db.add(
            AuditEvent(
                actor_user_id=admin.id,
                action="admin.user.update",
                resource_type="user",
                resource_id=user.id,
                details=changes,
            )
        )
    db.commit()
    identities = list(db.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user.id)))
    return user_payload(user, identities)


@router.post("/users", status_code=201)
def create_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_csrf),
) -> dict:
    if admin.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可执行此操作")
    existing = db.scalar(
        select(AuthIdentity).where(
            AuthIdentity.provider == "local",
            AuthIdentity.provider_user_id == payload.username,
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "用户名已存在")
    user = User(display_name=payload.display_name, role=payload.role)
    db.add(user)
    db.flush()
    db.add(
        AuthIdentity(
            user_id=user.id,
            provider="local",
            provider_user_id=payload.username,
            password_hash=hash_password(payload.password),
        )
    )
    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="admin.user.create",
            resource_type="user",
            resource_id=user.id,
            details={"role": payload.role},
        )
    )
    db.commit()
    identities = list(db.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user.id)))
    return user_payload(user, identities)


@router.post("/templates/{template_id}/approve")
def approve_template(
    template_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict:
    if admin.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可执行此操作")
    template = db.get(Template, template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "模板不存在")
    master = settings.template_dir / "master.docx"
    actual_hash = hashlib.sha256(master.read_bytes()).hexdigest()
    if actual_hash != template.master_sha256:
        raise HTTPException(status.HTTP_409_CONFLICT, "母版哈希与已登记版本不一致")
    template.status = "approved"
    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="template.approve",
            resource_type="template",
            resource_id=template.id,
            details={"master_sha256": actual_hash},
        )
    )
    db.commit()
    return {"id": template.id, "status": template.status, "master_sha256": actual_hash}


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    del admin
    cutoff_7d = datetime.now(UTC) - timedelta(days=7)
    users = _user_map(db)

    cabinet_projects = db.scalars(select(Project)).all()
    cabinet_plan_projects = db.scalars(select(CabinetPlanProject)).all()
    boost_projects = db.scalars(select(BoostProject)).all()
    product_plan_projects = db.scalars(select(ProductPlanProject)).all()

    by_kind = {
        "cabinet": len(cabinet_projects),
        "cabinet-plan": len(cabinet_plan_projects),
        "boost": len(boost_projects),
        "aio": sum(1 for p in product_plan_projects if p.product_kind == "aio"),
        "battery-box": sum(1 for p in product_plan_projects if p.product_kind == "battery-box"),
    }

    all_docs = [
        *db.scalars(select(GeneratedDocument)).all(),
        *db.scalars(select(CabinetPlanGeneratedDocument)).all(),
        *db.scalars(select(BoostGeneratedDocument)).all(),
        *db.scalars(select(ProductPlanGeneratedDocument)).all(),
    ]
    generated_7d = sum(1 for doc in all_docs if _is_within(doc.created_at, cutoff_7d))

    all_tasks = [
        *db.scalars(select(DocumentGenerationTask)).all(),
        *db.scalars(select(CabinetPlanGenerationTask)).all(),
        *db.scalars(select(BoostGenerationTask)).all(),
        *db.scalars(select(ProductPlanGenerationTask)).all(),
    ]
    failed_tasks_7d = sum(
        1 for task in all_tasks if task.status == "failed" and _is_within(task.created_at, cutoff_7d)
    )
    queued_or_running_tasks = sum(
        1 for task in all_tasks if task.status in ("queued", "running")
    )

    all_sources = [
        *db.scalars(select(CabinetPlanSourceFile)).all(),
        *db.scalars(select(BoostSourceFile)).all(),
        *db.scalars(select(ProductPlanSourceFile)).all(),
    ]
    failed_sources_7d = sum(
        1 for src in all_sources if src.status != "parsed" and _is_within(src.created_at, cutoff_7d)
    )

    open_feedbacks = len(
        db.scalars(select(UserFeedback.id).where(UserFeedback.status == "open")).all()
    )

    recent_events = db.scalars(
        select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(30)
    ).all()
    active_user_ids_7d: set[str] = set()
    for ev in db.scalars(
        select(AuditEvent).where(AuditEvent.created_at >= cutoff_7d)
    ).all():
        if ev.actor_user_id:
            active_user_ids_7d.add(ev.actor_user_id)
    for proj in (*cabinet_projects, *cabinet_plan_projects, *boost_projects, *product_plan_projects):
        if _is_within(proj.updated_at, cutoff_7d):
            active_user_ids_7d.add(proj.created_by)

    return {
        "users": {
            "total": len(users),
            "active_7d": len(active_user_ids_7d),
        },
        "projects": {
            "total": sum(by_kind.values()),
            "by_kind": by_kind,
        },
        "documents": {
            "total_generated": len(all_docs),
            "generated_7d": generated_7d,
        },
        "alerts": {
            "failed_tasks_7d": failed_tasks_7d,
            "queued_or_running_tasks": queued_or_running_tasks,
            "failed_sources_7d": failed_sources_7d,
            "open_feedbacks": open_feedbacks,
        },
        "recent_activity": [
            {
                "id": ev.id,
                "actor_user_id": ev.actor_user_id,
                "actor_name": users[ev.actor_user_id].display_name
                if ev.actor_user_id and ev.actor_user_id in users
                else "系统",
                "action": ev.action,
                "resource_type": ev.resource_type,
                "resource_id": ev.resource_id,
                "details": ev.details or {},
                "created_at": utc_iso(ev.created_at),
            }
            for ev in recent_events
        ],
    }


@router.get("/projects")
def admin_projects(
    kind: str | None = Query(default=None),
    owner_id: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    only_issues: bool = Query(default=False),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[dict]:
    del admin
    users = _user_map(db)

    def latest_by_project(rows) -> dict[str, object]:
        result: dict[str, object] = {}
        for row in rows:
            prev = result.get(row.project_id)
            if prev is None or as_utc(row.created_at) > as_utc(prev.created_at):
                result[row.project_id] = row
        return result

    def count_by_project(rows) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in rows:
            counts[row.project_id] = counts.get(row.project_id, 0) + 1
        return counts

    items: list[dict] = []

    def append_plan_projects(
        proj_kind: str, projects_list, sources_list, tasks_list, docs_list
    ) -> None:
        business_label, doc_label = KIND_META[proj_kind]
        latest_source = latest_by_project(sources_list)
        latest_task = latest_by_project(tasks_list)
        latest_doc = latest_by_project(docs_list)
        doc_counts = count_by_project(docs_list)
        for proj in projects_list:
            src = latest_source.get(proj.id)
            task = latest_task.get(proj.id)
            doc = latest_doc.get(proj.id)
            gen_count = doc_counts.get(proj.id, 0)

            src_payload = None
            if src is not None:
                err_cnt, warn_cnt = _issue_counts(src.issues)
                summary = src.summary or {}
                src_payload = {
                    "id": src.id,
                    "original_filename": src.original_filename,
                    "status": src.status,
                    "error_count": err_cnt,
                    "warning_count": warn_cnt,
                    "chapter_count": summary.get("chapter_count", 0),
                    "image_count": summary.get("image_count", 0),
                    "created_at": utc_iso(src.created_at),
                }

            task_payload = None
            if task is not None:
                task_payload = {
                    "id": task.id,
                    "status": task.status,
                    "error_code": task.error_code,
                    "error_detail": task.error_detail,
                    "created_at": utc_iso(task.created_at),
                    "completed_at": utc_iso(task.completed_at),
                }

            if task is not None and task.status in ("queued", "running"):
                stage = "generating"
            elif task is not None and task.status == "failed":
                stage = "failed"
            elif gen_count > 0:
                stage = "generated"
            elif src is None:
                stage = "empty"
            elif src.status != "parsed":
                stage = "parse_error"
            else:
                stage = "ready"

            items.append(
                {
                    "id": proj.id,
                    "kind": proj_kind,
                    "business_label": business_label,
                    "doc_label": doc_label,
                    "name": proj.name,
                    "description": proj.description or "",
                    "owner_id": proj.created_by,
                    "owner_name": users[proj.created_by].display_name
                    if proj.created_by in users
                    else "未知用户",
                    "stage": stage,
                    "source_file": src_payload,
                    "latest_task": task_payload,
                    "latest_document": {
                        "id": doc.id,
                        "created_at": utc_iso(doc.created_at),
                    }
                    if doc is not None
                    else None,
                    "generated_count": gen_count,
                    "created_at": utc_iso(proj.created_at),
                    "updated_at": utc_iso(proj.updated_at),
                }
            )

    # Cabinet report projects
    cab_tasks = db.scalars(select(DocumentGenerationTask)).all()
    cab_docs = db.scalars(select(GeneratedDocument)).all()
    cab_latest_task = latest_by_project(cab_tasks)
    cab_latest_doc = latest_by_project(cab_docs)
    cab_doc_counts = count_by_project(cab_docs)
    for proj in db.scalars(select(Project)).all():
        task = cab_latest_task.get(proj.id)
        doc = cab_latest_doc.get(proj.id)
        gen_count = cab_doc_counts.get(proj.id, 0)
        if task is not None and task.status in ("queued", "running"):
            stage = "generating"
        elif task is not None and task.status == "failed":
            stage = "failed"
        elif gen_count > 0:
            stage = "generated"
        else:
            stage = "ready"
        items.append(
            {
                "id": proj.id,
                "kind": "cabinet",
                "business_label": "工商业柜",
                "doc_label": "测试报告",
                "name": proj.name,
                "description": proj.description or "",
                "owner_id": proj.created_by,
                "owner_name": users[proj.created_by].display_name
                if proj.created_by in users
                else "未知用户",
                "stage": stage,
                "source_file": None,
                "latest_task": {
                    "id": task.id,
                    "status": task.status,
                    "error_code": task.error_code,
                    "error_detail": task.error_detail,
                    "created_at": utc_iso(task.created_at),
                    "completed_at": utc_iso(task.completed_at),
                }
                if task is not None
                else None,
                "latest_document": {
                    "id": doc.id,
                    "created_at": utc_iso(doc.created_at),
                }
                if doc is not None
                else None,
                "generated_count": gen_count,
                "created_at": utc_iso(proj.created_at),
                "updated_at": utc_iso(proj.updated_at),
            }
        )

    append_plan_projects(
        "cabinet-plan",
        db.scalars(select(CabinetPlanProject)).all(),
        db.scalars(select(CabinetPlanSourceFile)).all(),
        db.scalars(select(CabinetPlanGenerationTask)).all(),
        db.scalars(select(CabinetPlanGeneratedDocument)).all(),
    )
    append_plan_projects(
        "boost",
        db.scalars(select(BoostProject)).all(),
        db.scalars(select(BoostSourceFile)).all(),
        db.scalars(select(BoostGenerationTask)).all(),
        db.scalars(select(BoostGeneratedDocument)).all(),
    )

    product_projects = db.scalars(select(ProductPlanProject)).all()
    product_sources = db.scalars(select(ProductPlanSourceFile)).all()
    product_tasks = db.scalars(select(ProductPlanGenerationTask)).all()
    product_docs = db.scalars(select(ProductPlanGeneratedDocument)).all()
    for pkind in ("aio", "battery-box"):
        sub_projects = [p for p in product_projects if p.product_kind == pkind]
        sub_ids = {p.id for p in sub_projects}
        append_plan_projects(
            pkind,
            sub_projects,
            [s for s in product_sources if s.project_id in sub_ids],
            [t for t in product_tasks if t.project_id in sub_ids],
            [d for d in product_docs if d.project_id in sub_ids],
        )

    q = (keyword or "").strip().lower()
    filtered = []
    for item in items:
        if kind and kind != "all" and item["kind"] != kind:
            continue
        if owner_id and owner_id != "all" and item["owner_id"] != owner_id:
            continue
        if only_issues and item["stage"] not in ("failed", "parse_error"):
            continue
        if q:
            haystack = f"{item['name']} {item['description']} {item['owner_name']}".lower()
            if q not in haystack:
                continue
        filtered.append(item)

    filtered.sort(key=lambda entry: entry["updated_at"] or "", reverse=True)
    return filtered


@router.get("/tasks")
def admin_tasks(
    status_filter: str = Query(default="all", alias="status"),
    kind: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[dict]:
    del admin
    users = _user_map(db)
    results: list[dict] = []

    def add_tasks(proj_kind: str, projects_by_id: dict, tasks_list, docs_by_task: dict) -> None:
        business_label, doc_label = KIND_META[proj_kind]
        for task in tasks_list:
            proj = projects_by_id.get(task.project_id)
            doc = docs_by_task.get(task.id)
            owner_id = proj.created_by if proj is not None else task.requested_by
            results.append(
                {
                    "id": task.id,
                    "kind": proj_kind,
                    "business_label": business_label,
                    "doc_label": doc_label,
                    "project_id": task.project_id,
                    "project_name": proj.name if proj is not None else "(已删除项目)",
                    "owner_id": owner_id,
                    "owner_name": users[owner_id].display_name if owner_id in users else "未知用户",
                    "status": task.status,
                    "phase": task.phase,
                    "progress_percent": task.progress_percent,
                    "progress_message": task.progress_message,
                    "error_code": task.error_code,
                    "error_detail": task.error_detail,
                    "attempts": task.attempts,
                    "duration_seconds": _duration_seconds(task.started_at, task.completed_at),
                    "document_id": doc.id if doc is not None else None,
                    "created_at": utc_iso(task.created_at),
                    "started_at": utc_iso(task.started_at),
                    "completed_at": utc_iso(task.completed_at),
                }
            )

    add_tasks(
        "cabinet",
        {p.id: p for p in db.scalars(select(Project)).all()},
        db.scalars(select(DocumentGenerationTask)).all(),
        {d.task_id: d for d in db.scalars(select(GeneratedDocument)).all()},
    )
    add_tasks(
        "cabinet-plan",
        {p.id: p for p in db.scalars(select(CabinetPlanProject)).all()},
        db.scalars(select(CabinetPlanGenerationTask)).all(),
        {d.task_id: d for d in db.scalars(select(CabinetPlanGeneratedDocument)).all()},
    )
    add_tasks(
        "boost",
        {p.id: p for p in db.scalars(select(BoostProject)).all()},
        db.scalars(select(BoostGenerationTask)).all(),
        {d.task_id: d for d in db.scalars(select(BoostGeneratedDocument)).all()},
    )
    prod_projects = {p.id: p for p in db.scalars(select(ProductPlanProject)).all()}
    prod_docs = {d.task_id: d for d in db.scalars(select(ProductPlanGeneratedDocument)).all()}
    for task in db.scalars(select(ProductPlanGenerationTask)).all():
        proj = prod_projects.get(task.project_id)
        pkind = proj.product_kind if proj is not None and proj.product_kind in KIND_META else "aio"
        add_tasks(pkind, prod_projects, [task], prod_docs)

    filtered = []
    for item in results:
        if kind and kind != "all" and item["kind"] != kind:
            continue
        if status_filter == "failed" and item["status"] != "failed":
            continue
        if status_filter == "active" and item["status"] not in ("queued", "running"):
            continue
        if status_filter == "succeeded" and item["status"] != "succeeded":
            continue
        filtered.append(item)

    filtered.sort(key=lambda entry: entry["created_at"] or "", reverse=True)
    return filtered[:100]


@router.get("/source-issues")
def admin_source_issues(
    only_errors: bool = Query(default=True),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[dict]:
    del admin
    users = _user_map(db)
    results: list[dict] = []

    def add_sources(proj_kind: str, projects_by_id: dict, sources_list) -> None:
        business_label, doc_label = KIND_META[proj_kind]
        for src in sources_list:
            err_cnt, warn_cnt = _issue_counts(src.issues)
            if only_errors and src.status == "parsed" and err_cnt == 0 and warn_cnt == 0:
                continue
            proj = projects_by_id.get(src.project_id)
            owner_id = proj.created_by if proj is not None else src.uploaded_by
            results.append(
                {
                    "id": src.id,
                    "kind": proj_kind,
                    "business_label": business_label,
                    "doc_label": doc_label,
                    "project_id": src.project_id,
                    "project_name": proj.name if proj is not None else "(已删除项目)",
                    "owner_name": users[owner_id].display_name if owner_id in users else "未知用户",
                    "original_filename": src.original_filename,
                    "status": src.status,
                    "error_count": err_cnt,
                    "warning_count": warn_cnt,
                    "issues": src.issues or [],
                    "created_at": utc_iso(src.created_at),
                }
            )

    add_sources(
        "cabinet-plan",
        {p.id: p for p in db.scalars(select(CabinetPlanProject)).all()},
        db.scalars(select(CabinetPlanSourceFile)).all(),
    )
    add_sources(
        "boost",
        {p.id: p for p in db.scalars(select(BoostProject)).all()},
        db.scalars(select(BoostSourceFile)).all(),
    )
    prod_projects = {p.id: p for p in db.scalars(select(ProductPlanProject)).all()}
    for src in db.scalars(select(ProductPlanSourceFile)).all():
        proj = prod_projects.get(src.project_id)
        pkind = proj.product_kind if proj is not None and proj.product_kind in KIND_META else "aio"
        add_sources(pkind, prod_projects, [src])

    results.sort(key=lambda entry: entry["created_at"] or "", reverse=True)
    return results[:60]


@router.get("/source-files/{kind}/{source_id}/download")
def admin_download_source_file(
    kind: str,
    source_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> FileResponse:
    if kind == "cabinet-plan":
        row = db.get(CabinetPlanSourceFile, source_id)
        proj = db.get(CabinetPlanProject, row.project_id) if row else None
    elif kind == "boost":
        row = db.get(BoostSourceFile, source_id)
        proj = db.get(BoostProject, row.project_id) if row else None
    elif kind in ("aio", "battery-box"):
        row = db.get(ProductPlanSourceFile, source_id)
        proj = db.get(ProductPlanProject, row.project_id) if row else None
    else:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "不支持的业务类型")

    if row is None or not Path(row.original_path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "原始 Excel 文件不存在")

    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="admin.inspect.source_file",
            resource_type=f"{kind}_source_file",
            resource_id=row.id,
            details={
                "project_id": row.project_id,
                "owner_id": proj.created_by if proj else None,
                "filename": row.original_filename,
            },
        )
    )
    db.commit()
    return FileResponse(row.original_path, media_type=XLSX_MEDIA_TYPE, filename=row.original_filename)


@router.get("/documents/{kind}/{document_id}/download")
def admin_download_document(
    kind: str,
    document_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> FileResponse:
    if kind == "cabinet":
        doc = db.get(GeneratedDocument, document_id)
        proj = db.get(Project, doc.project_id) if doc else None
    elif kind == "cabinet-plan":
        doc = db.get(CabinetPlanGeneratedDocument, document_id)
        proj = db.get(CabinetPlanProject, doc.project_id) if doc else None
    elif kind == "boost":
        doc = db.get(BoostGeneratedDocument, document_id)
        proj = db.get(BoostProject, doc.project_id) if doc else None
    elif kind in ("aio", "battery-box"):
        doc = db.get(ProductPlanGeneratedDocument, document_id)
        proj = db.get(ProductPlanProject, doc.project_id) if doc else None
    else:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "不支持的业务类型")

    if doc is None or not Path(doc.file_path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "生成文档不存在")

    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="admin.inspect.document",
            resource_type=f"{kind}_document",
            resource_id=doc.id,
            details={
                "project_id": doc.project_id,
                "owner_id": proj.created_by if proj else None,
            },
        )
    )
    db.commit()
    local_created = as_utc(doc.created_at).astimezone(ZoneInfo(get_settings().display_timezone))
    base_name = (proj.name if proj and proj.name else kind).replace("/", "_").replace("\\", "_")
    return FileResponse(
        doc.file_path,
        media_type=DOCX_MEDIA_TYPE,
        filename=f"{base_name}-{local_created:%Y%m%d-%H%M%S}.docx",
    )


@router.get("/feedbacks")
def admin_list_feedbacks(
    status_filter: str = Query(default="all", alias="status"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[dict]:
    del admin
    users = _user_map(db)
    stmt = select(UserFeedback).order_by(UserFeedback.created_at.desc())
    if status_filter in ("open", "resolved"):
        stmt = stmt.where(UserFeedback.status == status_filter)
    rows = db.scalars(stmt.limit(100)).all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "user_name": users[row.user_id].display_name if row.user_id in users else "未知用户",
            "category": row.category,
            "content": row.content,
            "context_kind": row.context_kind,
            "context_project_id": row.context_project_id,
            "context_project_name": row.context_project_name,
            "context_step": row.context_step,
            "status": row.status,
            "admin_note": row.admin_note,
            "resolved_by_name": users[row.resolved_by].display_name
            if row.resolved_by and row.resolved_by in users
            else None,
            "resolved_at": utc_iso(row.resolved_at),
            "created_at": utc_iso(row.created_at),
        }
        for row in rows
    ]


@router.patch("/feedbacks/{feedback_id}")
def admin_update_feedback(
    feedback_id: str,
    payload: AdminFeedbackUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_csrf),
) -> dict:
    if admin.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可执行此操作")
    row = db.get(UserFeedback, feedback_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "反馈记录不存在")
    changes: dict = {}
    if payload.status is not None and payload.status != row.status:
        row.status = payload.status
        changes["status"] = payload.status
        if payload.status == "resolved":
            row.resolved_by = admin.id
            row.resolved_at = datetime.now(UTC)
        else:
            row.resolved_by = None
            row.resolved_at = None
    if payload.admin_note is not None and payload.admin_note != row.admin_note:
        row.admin_note = payload.admin_note.strip()
        changes["admin_note"] = bool(row.admin_note)
    if changes:
        db.add(
            AuditEvent(
                actor_user_id=admin.id,
                action="admin.feedback.update",
                resource_type="feedback",
                resource_id=row.id,
                details=changes,
            )
        )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "status": row.status,
        "admin_note": row.admin_note,
        "resolved_at": utc_iso(row.resolved_at),
    }
