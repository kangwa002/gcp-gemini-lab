"""文档/PDF 智能提炼核心模块（供第 1 阶段本地脚本与第 2 阶段 Cloud Run Web 服务共用）。"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.1-flash-lite",
)
TRANSIENT_STATUS_CODES = {429, 503, 504}
MAX_INLINE_BYTES = 20 * 1024 * 1024  # Gemini 内联文件单次请求上限 20MB

MIME_TYPE_BY_SUFFIX: dict[str, str] = {
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".txt": "text/plain",
}

EXTRACTION_PROMPT = (
    "请阅读这份文档内容，用简洁清晰的简体中文提炼核心信息，并严格按照给定的 JSON 结构输出。"
    "不要编造原文中不存在的事实。"
)


class DocumentInsight(BaseModel):
    """文档结构化提炼结果。"""

    title: str = Field(description="文档标题；若原文无标题，请根据内容提炼一个简短标题。")
    document_type: str = Field(description="文档类型，例如：技术文档、研究报告、会议纪要、教程、合同、其他。")
    one_sentence_summary: str = Field(description="用一句话概括文档最核心的结论或目的。")
    key_points: list[str] = Field(description="3 到 5 条最关键的要点或结论。")
    tags: list[str] = Field(description="3 到 5 个便于检索分类的简短标签。")
    action_items: list[str] = Field(default_factory=list, description="若文档包含待办、建议或下一步行动，请列出；否则返回空列表。")


def _get_api_key() -> str:
    """从环境变量读取 GEMINI_API_KEY 并做基础有效性检查。"""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or "替换为" in api_key or api_key == "your_api_key_here":
        raise RuntimeError(
            "未检测到有效的 GEMINI_API_KEY。请先复制 .env.example 为 .env，并填入你的 Google AI Studio 免费 API Key。"
        )
    return api_key


def _candidate_models(model: str | None) -> list[str]:
    """生成按优先级排列且去重的候选模型列表，用于免费层高负载时自动降级。"""
    primary = (model or os.getenv("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    return list(dict.fromkeys([primary, *FALLBACK_MODELS]))


def _build_content_parts(data: bytes, filename: str) -> list[object]:
    """根据文件扩展名构造 Gemini 多模态输入内容。"""
    suffix = Path(filename).suffix.lower()
    mime_type = MIME_TYPE_BY_SUFFIX.get(suffix)
    if not mime_type:
        supported = ", ".join(sorted(MIME_TYPE_BY_SUFFIX))
        raise ValueError(f"暂不支持的文件类型 '{suffix}'，当前支持：{supported}")
    if not data:
        raise ValueError("文档内容为空，无法提炼。")
    if len(data) > MAX_INLINE_BYTES:
        raise ValueError("单文件大小超过 20MB 内联上限，请先压缩或拆分后再试。")

    if suffix == ".pdf":
        file_part = types.Part.from_bytes(data=data, mime_type=mime_type)
        return [file_part, EXTRACTION_PROMPT]

    text = data.decode("utf-8", errors="replace")
    return [f"文件名：{filename}\n\n{EXTRACTION_PROMPT}\n\n---\n{text}"]


def extract_document_bytes(
    data: bytes,
    filename: str,
    model: str | None = None,
) -> DocumentInsight:
    """从文件字节内容中调用 Gemini 提炼结构化信息，并在免费层高负载时自动切换备选模型。"""
    client = genai.Client(
        api_key=_get_api_key(),
        http_options=types.HttpOptions(
            timeout=25000,
            retry_options=types.HttpRetryOptions(attempts=2, initial_delay=0.5, max_delay=2.0),
        ),
    )
    contents = _build_content_parts(data=data, filename=filename)
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=DocumentInsight,
        temperature=0.2,
    )

    candidates = _candidate_models(model)
    last_error: Exception | None = None

    for idx, candidate in enumerate(candidates):
        try:
            response = client.models.generate_content(
                model=candidate,
                contents=contents,
                config=config,
            )
            if response.parsed is not None:
                return response.parsed
            return DocumentInsight.model_validate_json(response.text)
        except errors.APIError as exc:
            # 仅对限流/高负载等临时故障降级，鉴权或参数错误直接抛出
            if exc.code not in TRANSIENT_STATUS_CODES or idx == len(candidates) - 1:
                raise
            last_error = exc
            logger.warning("模型 %s 暂时高负载（%s），自动切换备选模型 %s", candidate, exc.code, candidates[idx + 1])
        except TimeoutError as exc:
            if idx == len(candidates) - 1:
                raise
            last_error = exc
            logger.warning("模型 %s 请求超时，自动切换备选模型 %s", candidate, candidates[idx + 1])

    raise RuntimeError(f"所有候选模型均暂不可用：{last_error}")


def extract_document_file(file_path: Path, model: str | None = None) -> DocumentInsight:
    """从本地文件路径读取文档并调用 Gemini 提炼结构化信息。"""
    if not file_path.is_file():
        raise FileNotFoundError(f"找不到目标文件：{file_path}")
    return extract_document_bytes(
        data=file_path.read_bytes(),
        filename=file_path.name,
        model=model,
    )
