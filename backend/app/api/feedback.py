from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditEvent, User, UserFeedback
from ..schemas import FeedbackCreate
from ..time_utils import utc_iso
from .deps import current_user, require_csrf

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", status_code=201)
def create_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> dict:
    item = UserFeedback(
        user_id=user.id,
        category=payload.category,
        content=payload.content.strip(),
        context_kind=payload.context_kind.strip(),
        context_project_id=payload.context_project_id.strip(),
        context_project_name=payload.context_project_name.strip(),
        context_step=payload.context_step.strip(),
    )
    db.add(item)
    db.flush()
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            action="feedback.create",
            resource_type="feedback",
            resource_id=item.id,
            details={
                "category": item.category,
                "context_kind": item.context_kind,
                "context_project_name": item.context_project_name,
            },
        )
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "category": item.category,
        "content": item.content,
        "status": item.status,
        "created_at": utc_iso(item.created_at),
    }


@router.get("/mine")
def list_my_feedbacks(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[dict]:
    rows = db.scalars(
        select(UserFeedback)
        .where(UserFeedback.user_id == user.id)
        .order_by(UserFeedback.created_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": row.id,
            "category": row.category,
            "content": row.content,
            "context_kind": row.context_kind,
            "context_project_name": row.context_project_name,
            "status": row.status,
            "admin_note": row.admin_note,
            "created_at": utc_iso(row.created_at),
            "resolved_at": utc_iso(row.resolved_at),
        }
        for row in rows
    ]
