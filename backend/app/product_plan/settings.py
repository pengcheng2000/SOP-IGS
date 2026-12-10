"""Product registry and settings for shared test-plan workflows (All in One, 电池箱)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from ..config import REPOSITORY_ROOT, get_settings


@dataclass(frozen=True)
class ProductSpec:
    kind: str
    template_key: str
    label: str
    subtitle: str
    template_filename: str
    default_doc_name: str
    tag_color: str


PRODUCTS: dict[str, ProductSpec] = {
    "aio": ProductSpec(
        kind="aio",
        template_key="aio-test-plan",
        label="All in One",
        subtitle="All in One 储能一体机相关测试",
        template_filename="All-in-One测试方案测试项分类表-标准模板.xlsx",
        default_doc_name="All in One测试方案",
        tag_color="geekblue",
    ),
    "battery-box": ProductSpec(
        kind="battery-box",
        template_key="battery-box-test-plan",
        label="电池箱",
        subtitle="电池箱相关测试",
        template_filename="电池箱测试方案测试项分类表-标准模板.xlsx",
        default_doc_name="电池箱测试方案",
        tag_color="volcano",
    ),
}


@dataclass(frozen=True)
class ProductPlanSettings:
    spec: ProductSpec
    template_dir: Path
    max_source_file_bytes: int = 30 * 1024 * 1024
    max_images: int = 150

    @property
    def data_dir(self) -> Path:
        return get_settings().data_root / "product_plan" / self.spec.kind

    @property
    def sources_dir(self) -> Path:
        return self.data_dir / "sources"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def temp_dir(self) -> Path:
        return self.data_dir / "temp"

    @property
    def master(self) -> Path:
        return self.template_dir / "master.docx"


def get_product_plan_settings(kind: str) -> ProductPlanSettings:
    spec = PRODUCTS.get(kind)
    if spec is None:
        raise KeyError(f"未知产品类型：{kind}")
    return ProductPlanSettings(
        spec=spec,
        template_dir=REPOSITORY_ROOT / "templates" / spec.template_key / "v1",
    )


def all_product_plan_settings() -> list[ProductPlanSettings]:
    return [get_product_plan_settings(kind) for kind in PRODUCTS]


@lru_cache
def _load_manifest(path: str, mtime_ns: int) -> dict:
    del mtime_ns
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError("测试方案模板配置无法读取") from exc
    required = {
        "template_key",
        "version",
        "master_sha256",
        "source_sha256",
        "manifest_version",
        "fields",
        "heading_numbering",
        "list_abstract_nums",
    }
    if not isinstance(data, dict) or not required <= data.keys():
        raise ValueError("测试方案模板配置缺少必要字段")
    return data


def load_manifest(directory: Path) -> dict:
    path = directory / "manifest.yaml"
    return _load_manifest(str(path), path.stat().st_mtime_ns)
