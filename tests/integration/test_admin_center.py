from __future__ import annotations

import importlib
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select


def _make_invalid_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "随便表"
    ws["A1"] = "无格式列的旧表"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_admin_center_observability_feedback_and_audited_download(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATABASE_URL", f"sqlite:///{(tmp_path / 'admin_center.db').as_posix()}")
    monkeypatch.setenv("SOP_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("SOP_BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")
    config = importlib.import_module("app.config")
    config.get_settings.cache_clear()
    main = importlib.import_module("app.main")
    from app.db import SessionLocal
    from app.models import AuditEvent

    with TestClient(main.app) as admin_client, TestClient(main.app) as user_client:
        admin_login = admin_client.post(
            "/api/auth/login", json={"username": "admin", "password": "test-admin-password"}
        )
        assert admin_login.status_code == 200
        admin_headers = {"X-CSRF-Token": admin_login.json()["csrf_token"]}

        created_user = admin_client.post(
            "/api/admin/users",
            json={
                "username": "engineer1",
                "display_name": "测试工程师A",
                "password": "engineer-password-1",
                "role": "user",
            },
            headers=admin_headers,
        )
        assert created_user.status_code == 201

        user_login = user_client.post(
            "/api/auth/login", json={"username": "engineer1", "password": "engineer-password-1"}
        )
        assert user_login.status_code == 200
        user_headers = {"X-CSRF-Token": user_login.json()["csrf_token"]}

        # Non-admin must be blocked from admin center endpoints
        assert user_client.get("/api/admin/overview").status_code == 403
        assert user_client.get("/api/admin/projects").status_code == 403
        assert user_client.get("/api/admin/tasks").status_code == 403
        assert user_client.get("/api/admin/source-issues").status_code == 403
        assert user_client.get("/api/admin/feedbacks").status_code == 403

        # User creates a cabinet-plan project and uploads an invalid workbook
        proj_resp = user_client.post(
            "/api/cabinet-plans/projects",
            json={"name": "工程师A的方案", "description": "用于排查"},
            headers=user_headers,
        )
        assert proj_resp.status_code == 201
        project_id = proj_resp.json()["id"]

        upload_resp = user_client.post(
            f"/api/cabinet-plans/projects/{project_id}/source-file",
            files={
                "file": (
                    "broken.xlsx",
                    _make_invalid_xlsx(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers=user_headers,
        )
        assert upload_resp.status_code in (200, 201)
        source_id = upload_resp.json()["id"]

        # User submits feedback with project context
        fb_resp = user_client.post(
            "/api/feedback",
            json={
                "category": "template",
                "content": "旧表上传报错，不知道哪一列要填格式",
                "context_kind": "cabinet-plan",
                "context_project_id": project_id,
                "context_project_name": "工程师A的方案",
                "context_step": "source",
            },
            headers=user_headers,
        )
        assert fb_resp.status_code == 201
        feedback_id = fb_resp.json()["id"]

        # Admin still cannot mutate/open user's private project via normal workspace API
        assert admin_client.get(f"/api/cabinet-plans/projects/{project_id}").status_code == 404

        # Admin sees full observability in Admin Center
        overview = admin_client.get("/api/admin/overview").json()
        assert overview["users"]["total"] >= 2
        assert overview["projects"]["total"] >= 1
        assert overview["alerts"]["failed_sources_7d"] >= 1
        assert overview["alerts"]["open_feedbacks"] == 1

        projects = admin_client.get("/api/admin/projects?only_issues=true").json()
        match = next(p for p in projects if p["id"] == project_id)
        assert match["owner_name"] == "测试工程师A"
        assert match["stage"] == "parse_error"
        assert match["source_file"]["id"] == source_id

        issues = admin_client.get("/api/admin/source-issues?only_errors=true").json()
        assert any(item["id"] == source_id and item["error_count"] >= 1 for item in issues)

        # Admin performs read-only troubleshooting download of the user's Excel -> audited
        dl = admin_client.get(f"/api/admin/source-files/cabinet-plan/{source_id}/download")
        assert dl.status_code == 200
        assert len(dl.content) > 100

        with SessionLocal() as db:
            inspect_events = db.scalars(
                select(AuditEvent).where(AuditEvent.action == "admin.inspect.source_file")
            ).all()
            assert any(ev.resource_id == source_id for ev in inspect_events)

        # Non-admin cannot use admin download endpoint
        assert user_client.get(f"/api/admin/source-files/cabinet-plan/{source_id}/download").status_code == 403

        # Admin resolves feedback with a note, user sees it in /api/feedback/mine
        resolved = admin_client.patch(
            f"/api/admin/feedbacks/{feedback_id}",
            json={"status": "resolved", "admin_note": "已补充填写说明，请重新下载标准模板"},
            headers=admin_headers,
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "resolved"

        mine = user_client.get("/api/feedback/mine").json()
        assert mine[0]["id"] == feedback_id
        assert mine[0]["status"] == "resolved"
        assert "标准模板" in mine[0]["admin_note"]
