"""Bootstrap product-plan tables and template registry records for all configured products."""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy import select

from ..cabinet_plan.templates import apply_template_manifest
from ..db import Base, SessionLocal, engine
from ..models import Template
from .models import PRODUCT_PLAN_TABLES
from .settings import ProductPlanSettings, all_product_plan_settings, load_manifest

LOGGER = logging.getLogger("sop.product-plan")


def _bootstrap_single(settings: ProductPlanSettings) -> bool:
    for directory in (settings.sources_dir, settings.outputs_dir, settings.temp_dir):
        directory.mkdir(parents=True, exist_ok=True)
    manifest_path = settings.template_dir / "manifest.yaml"
    if not manifest_path.is_file() or not settings.master.is_file():
        LOGGER.warning("%s template not found under %s", settings.spec.template_key, settings.template_dir)
        return False
    manifest = load_manifest(settings.template_dir)
    actual = hashlib.sha256(settings.master.read_bytes()).hexdigest()
    if actual != manifest["master_sha256"]:
        LOGGER.error("%s master.docx sha256 does not match manifest.yaml", settings.spec.template_key)
        return False
    with SessionLocal.begin() as db:
        template = db.scalar(
            select(Template).where(
                Template.key == manifest["template_key"],
                Template.version == manifest["version"],
            )
        )
        if template is None:
            template = Template(
                key=manifest["template_key"],
                version=manifest["version"],
                source_sha256=manifest["source_sha256"],
                master_sha256=manifest["master_sha256"],
                manifest_version=manifest["manifest_version"],
                status="review_required",
            )
            db.add(template)
        apply_template_manifest(template, manifest)
    return True


def bootstrap_product_plans(kinds: list[str] | None = None) -> dict[str, bool]:
    Base.metadata.create_all(bind=engine, tables=PRODUCT_PLAN_TABLES)
    results: dict[str, bool] = {}
    for settings in all_product_plan_settings():
        if kinds is not None and settings.spec.kind not in kinds:
            continue
        results[settings.spec.kind] = _bootstrap_single(settings)
    return results
