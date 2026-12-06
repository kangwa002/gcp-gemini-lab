"""轻量级访问口令鉴权模块（支持环境变量/Secret Manager 注入 ACCESS_TOKEN）。"""

from __future__ import annotations

import hashlib
import hmac
import os

from fastapi import HTTPException, Request

COOKIE_NAME = "gcp_gemini_lab_session"


def get_access_token() -> str:
    """读取配置的访问口令；未配置或为空时表示不启用登录校验。"""
    return os.getenv("ACCESS_TOKEN", "").strip()


def is_auth_enabled() -> bool:
    """判断是否启用了访问口令校验。"""
    return bool(get_access_token())


def make_session_token(access_token: str) -> str:
    """根据访问口令生成签名会话凭证，避免在 Cookie 中存放明文口令。"""
    return hmac.new(
        access_token.encode("utf-8"),
        b"gcp-gemini-lab-session-v1",
        hashlib.sha256,
    ).hexdigest()


def verify_access_token(candidate: str) -> bool:
    """使用常量时间比较校验用户输入的访问口令。"""
    expected = get_access_token()
    if not expected:
        return True
    return hmac.compare_digest(candidate.strip(), expected)


def verify_request_auth(request: Request) -> bool:
    """检查请求头 X-Access-Token 或签名 Cookie 是否已通过鉴权。"""
    expected = get_access_token()
    if not expected:
        return True

    header_token = request.headers.get("X-Access-Token", "").strip()
    if header_token and hmac.compare_digest(header_token, expected):
        return True

    cookie_val = request.cookies.get(COOKIE_NAME, "").strip()
    if cookie_val and hmac.compare_digest(cookie_val, make_session_token(expected)):
        return True

    return False


def require_auth(request: Request) -> None:
    """FastAPI 路由依赖：未通过校验时返回 401。"""
    if not verify_request_auth(request):
        raise HTTPException(status_code=401, detail="未登录或访问口令无效，请先输入口令解锁。")
