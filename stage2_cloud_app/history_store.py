"""Firestore 提炼历史持久化模块（本地无 GCP 凭据时自动降级跳过）。"""

from __future__ import annotations

import logging
import os
from datetime import timezone
from functools import lru_cache
from typing import Any

from google.cloud import firestore

from extractor import DocumentInsight

logger = logging.getLogger(__name__)

DEFAULT_COLLECTION = "document_insights"


def _collection_name() -> str:
    """获取 Firestore 集合名称。"""
    return os.getenv("FIRESTORE_COLLECTION", DEFAULT_COLLECTION).strip() or DEFAULT_COLLECTION


@lru_cache(maxsize=1)
def _get_client() -> firestore.Client | None:
    """懒加载 Firestore 客户端；本地未配置凭据时返回 None 以保持降级可用。"""
    if os.getenv("DISABLE_FIRESTORE", "").strip().lower() in {"1", "true", "yes"}:
        return None
    try:
        return firestore.Client()
    except Exception as exc:  # noqa: BLE001 - 本地无 ADC 凭据时允许降级
        logger.warning("Firestore 未就绪，历史记录持久化将自动跳过：%s", exc)
        return None


def save_insight(
    filename: str,
    insight: DocumentInsight,
    source_type: str,
    file_size: int = 0,
    gcs_uri: str | None = None,
) -> str | None:
    """将单次文档提炼结果写入 Firestore，失败时仅记日志不阻断主流程。"""
    client = _get_client()
    if client is None:
        return None

    payload: dict[str, Any] = {
        "filename": filename,
        "source_type": source_type,
        "file_size": file_size,
        "gcs_uri": gcs_uri or "",
        **insight.model_dump(),
        "created_at": firestore.SERVER_TIMESTAMP,
    }
    try:
        _, doc_ref = client.collection(_collection_name()).add(payload)
        return doc_ref.id
    except Exception as exc:  # noqa: BLE001
        logger.warning("写入 Firestore 提炼历史失败：%s", exc)
        return None


def _serialize_doc(doc: Any) -> dict[str, Any]:
    """将 Firestore 文档快照转换为可序列化的字典。"""
    data = doc.to_dict() or {}
    created_at = data.get("created_at")
    if hasattr(created_at, "astimezone"):
        created_at_str = created_at.astimezone(timezone.utc).isoformat()
    elif created_at is not None:
        created_at_str = str(created_at)
    else:
        created_at_str = ""

    return {
        "id": doc.id,
        "filename": data.get("filename", ""),
        "source_type": data.get("source_type", ""),
        "file_size": data.get("file_size", 0),
        "gcs_uri": data.get("gcs_uri", ""),
        "title": data.get("title", ""),
        "document_type": data.get("document_type", ""),
        "one_sentence_summary": data.get("one_sentence_summary", ""),
        "key_points": data.get("key_points", []),
        "tags": data.get("tags", []),
        "action_items": data.get("action_items", []),
        "created_at": created_at_str,
    }


def _matches_filter(item: dict[str, Any], query_text: str, tag_text: str) -> bool:
    """判断单条记录是否匹配关键词与标签过滤条件。"""
    if tag_text:
        normalized_tags = {str(t).strip().lower() for t in item.get("tags", [])}
        if tag_text not in normalized_tags:
            return False

    if query_text:
        haystacks = [
            str(item.get("title", "")),
            str(item.get("one_sentence_summary", "")),
            str(item.get("filename", "")),
            str(item.get("document_type", "")),
            " ".join(str(t) for t in item.get("tags", [])),
        ]
        if not any(query_text in text.lower() for text in haystacks):
            return False

    return True


def get_insight(doc_id: str) -> dict[str, Any] | None:
    """按文档 ID 获取单条提炼记录。"""
    client = _get_client()
    if client is None or not doc_id.strip():
        return None
    try:
        doc = client.collection(_collection_name()).document(doc_id).get()
        if not doc.exists:
            return None
        return _serialize_doc(doc)
    except Exception as exc:  # noqa: BLE001
        logger.warning("读取 Firestore 单条记录失败：%s", exc)
        return None


def list_recent_insights(limit: int = 20, q: str = "", tag: str = "") -> list[dict[str, Any]]:
    """按创建时间倒序查询最近的提炼记录，并支持关键词与标签过滤。"""
    client = _get_client()
    if client is None:
        return []

    query_text = q.strip().lower()
    tag_text = tag.strip().lower()
    fetch_limit = max(limit * 4, 80) if (query_text or tag_text) else limit

    try:
        query = (
            client.collection(_collection_name())
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(fetch_limit)
        )
        items: list[dict[str, Any]] = []
        for doc in query.stream():
            item = _serialize_doc(doc)
            if _matches_filter(item, query_text=query_text, tag_text=tag_text):
                items.append(item)
                if len(items) >= limit:
                    break
        return items
    except Exception as exc:  # noqa: BLE001
        logger.warning("查询 Firestore 提炼历史失败：%s", exc)
        return []


def delete_insight(doc_id: str) -> bool:
    """从 Firestore 删除指定 ID 的提炼记录。"""
    client = _get_client()
    if client is None or not doc_id.strip():
        return False
    try:
        client.collection(_collection_name()).document(doc_id).delete()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("删除 Firestore 提炼记录失败：%s", exc)
        return False
