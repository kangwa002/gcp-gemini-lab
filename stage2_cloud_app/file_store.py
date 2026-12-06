"""Cloud Storage 原始文档归档模块（未配置存储桶或无 GCP 凭据时自动降级跳过）。"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from google.cloud import storage

logger = logging.getLogger(__name__)

CONTENT_TYPE_BY_SUFFIX: dict[str, str] = {
    ".pdf": "application/pdf",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}


def _bucket_name() -> str:
    """读取目标 GCS 存储桶名称。"""
    return os.getenv("GCS_BUCKET_NAME", "").strip()


@lru_cache(maxsize=1)
def _get_client() -> storage.Client | None:
    """懒加载 Cloud Storage 客户端；本地无凭据时返回 None 以保持降级可用。"""
    if not _bucket_name():
        return None
    try:
        return storage.Client()
    except Exception as exc:  # noqa: BLE001 - 本地无 ADC 凭据时允许降级
        logger.warning("Cloud Storage 未就绪，原文件归档将自动跳过：%s", exc)
        return None


def upload_source_file(data: bytes, filename: str) -> str | None:
    """将原始文件字节流归档至 GCS，成功返回 gs:// URI，失败或未启用时返回 None。"""
    bucket_name = _bucket_name()
    client = _get_client()
    if not bucket_name or client is None or not data:
        return None

    safe_name = Path(filename).name.replace("/", "_").replace("\\", "_") or "document"
    suffix = Path(safe_name).suffix.lower()
    content_type = CONTENT_TYPE_BY_SUFFIX.get(suffix, "application/octet-stream")
    now = datetime.now(timezone.utc)
    blob_name = f"uploads/{now:%Y/%m}/{uuid4().hex[:12]}_{safe_name}"

    try:
        blob = client.bucket(bucket_name).blob(blob_name)
        blob.upload_from_string(data, content_type=content_type)
        return f"gs://{bucket_name}/{blob_name}"
    except Exception as exc:  # noqa: BLE001
        logger.warning("上传文件到 Cloud Storage 失败：%s", exc)
        return None


def _resolve_blob(gcs_uri: str):
    """校验 gs:// URI 是否属于当前存储桶并返回对应的 Blob 对象。"""
    bucket_name = _bucket_name()
    client = _get_client()
    prefix = f"gs://{bucket_name}/"
    if not bucket_name or client is None or not gcs_uri.startswith(prefix):
        return None
    blob_name = gcs_uri[len(prefix):]
    if not blob_name:
        return None
    return client.bucket(bucket_name).blob(blob_name)


def download_source_file(gcs_uri: str) -> tuple[bytes, str] | None:
    """从当前配置的 GCS 存储桶读取已归档的原文件字节流与媒体类型。"""
    blob = _resolve_blob(gcs_uri)
    if blob is None:
        return None
    try:
        if not blob.exists():
            return None
        return blob.download_as_bytes(), (blob.content_type or "application/octet-stream")
    except Exception as exc:  # noqa: BLE001
        logger.warning("从 Cloud Storage 下载文件失败：%s", exc)
        return None


def delete_source_file(gcs_uri: str) -> bool:
    """从 GCS 删除指定归档文件，文件已不存在时也视为清理完成。"""
    blob = _resolve_blob(gcs_uri)
    if blob is None:
        return False
    try:
        if blob.exists():
            blob.delete()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("删除 Cloud Storage 归档文件失败：%s", exc)
        return False
