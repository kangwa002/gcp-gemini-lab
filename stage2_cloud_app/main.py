"""第 2 阶段 Web 服务：基于 FastAPI 的文档/PDF 智能提炼器（可部署到 Cloud Run）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from extractor import DocumentInsight, extract_document_bytes  # noqa: E402
from stage2_cloud_app.auth import (  # noqa: E402
    COOKIE_NAME,
    get_access_token,
    is_auth_enabled,
    make_session_token,
    require_auth,
    verify_access_token,
    verify_request_auth,
)
from stage2_cloud_app.file_store import delete_source_file, download_source_file, upload_source_file  # noqa: E402
from stage2_cloud_app.history_store import delete_insight, get_insight, list_recent_insights, save_insight  # noqa: E402

app = FastAPI(
    title="文档/PDF 智能提炼器",
    description="基于 Google Cloud Run + Gemini API 的轻量级文档结构化提炼服务",
    version="0.1.0",
)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>文档/PDF 智能提炼器</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; max-width: 760px; margin: 40px auto; padding: 0 16px; line-height: 1.6; color: #1f2937; }
    h1 { font-size: 1.6rem; }
    .card { border: 1px solid #e5e7eb; border-radius: 10px; padding: 20px; background: #f9fafb; }
    textarea { width: 100%; min-height: 140px; padding: 10px; border: 1px solid #d1d5db; border-radius: 6px; box-sizing: border-box; }
    button { margin-top: 12px; padding: 10px 18px; border: none; border-radius: 6px; background: #2563eb; color: #fff; cursor: pointer; font-size: 0.95rem; }
    button:disabled { background: #93c5fd; cursor: not-allowed; }
    pre { background: #111827; color: #f3f4f6; padding: 16px; border-radius: 8px; overflow-x: auto; white-space: pre-wrap; }
    .history-header { display: flex; justify-content: space-between; align-items: center; margin-top: 28px; }
    .history-header button { margin-top: 0; padding: 6px 12px; font-size: 0.85rem; background: #4b5563; }
    .history-list { display: flex; flex-direction: column; gap: 12px; margin-top: 12px; }
    .history-item { border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px; background: #ffffff; }
    .history-title { font-weight: 600; font-size: 1.05rem; margin-bottom: 4px; }
    .history-meta { font-size: 0.85rem; color: #6b7280; margin-bottom: 6px; }
    .history-summary { font-size: 0.95rem; margin-bottom: 6px; }
    .history-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
    .tag-btn { margin-top: 0; padding: 2px 8px; font-size: 0.8rem; border-radius: 999px; background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }
    .tag-btn:hover { background: #dbeafe; }
    .history-toolbar { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; align-items: center; }
    .history-toolbar input { flex: 1; min-width: 180px; padding: 7px 10px; border: 1px solid #d1d5db; border-radius: 6px; }
    .history-toolbar button { margin-top: 0; padding: 7px 12px; font-size: 0.85rem; }
    .reset-btn { background: #6b7280; }
    .history-actions { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .action-group { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
    .download-link { font-size: 0.85rem; color: #2563eb; text-decoration: none; white-space: nowrap; }
    .download-link:hover { text-decoration: underline; }
    .delete-btn { margin-top: 0; padding: 3px 9px; font-size: 0.8rem; background: #ef4444; color: #fff; border-radius: 5px; }
    .delete-btn:hover { background: #dc2626; }
    .export-btn { margin-top: 0; padding: 4px 10px; font-size: 0.82rem; background: #059669; color: #fff; border-radius: 5px; }
    .export-btn:hover { background: #047857; }
    .export-btn:disabled { background: #a7f3d0; cursor: not-allowed; }
    .result-header { display: flex; justify-content: space-between; align-items: center; margin-top: 20px; }
    .file-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .clear-btn { margin-top: 0; padding: 4px 10px; font-size: 0.82rem; background: #6b7280; display: none; }
    .status-banner { margin-top: 12px; padding: 10px 12px; border-radius: 6px; font-size: 0.92rem; display: none; }
    .status-info { background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }
    .status-ok { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
    .status-err { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }
    .file-hint { font-size: 0.85rem; color: #4b5563; margin-top: 6px; }
    .top-bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .logout-btn { margin-top: 0; padding: 6px 12px; font-size: 0.85rem; background: #6b7280; display: none; }
    .auth-row { display: flex; gap: 10px; align-items: center; margin-top: 10px; flex-wrap: wrap; }
    .auth-row input { flex: 1; min-width: 200px; padding: 9px 12px; border: 1px solid #d1d5db; border-radius: 6px; }
    .auth-row button { margin-top: 0; }
  </style>
</head>
<body>
  <div class="top-bar">
    <h1>文档 / PDF 智能提炼器</h1>
    <button type="button" id="logoutBtn" class="logout-btn">退出登录</button>
  </div>
  <p>上传一份 <code>.pdf</code> / <code>.md</code> / <code>.txt</code> 文件，或直接粘贴一段文本，调用 Gemini 自动提取标题、摘要、要点与标签。</p>
  <div id="authCard" class="card" style="display:none;">
    <h3 style="margin-top:0;">请输入访问口令</h3>
    <p class="file-hint">当前服务已开启访问口令保护，验证一次后可正常上传、检索与下载。</p>
    <form id="authForm" class="auth-row">
      <input type="password" id="tokenInput" placeholder="输入 ACCESS_TOKEN 口令..." required />
      <button type="submit" id="authSubmitBtn">解锁使用</button>
    </form>
    <div id="authError" class="status-banner status-err"></div>
  </div>
  <div id="appContent" style="display:none;">
  <div class="card">
    <form id="extractForm">
      <div class="file-row">
        <label>上传文件（优先）：<input type="file" id="fileInput" name="file" accept=".pdf,.md,.txt" /></label>
        <button type="button" id="clearFileBtn" class="clear-btn">清除文件</button>
      </div>
      <div id="fileHint" class="file-hint">支持 .pdf / .md / .txt，单文件最大 20MB。</div>
      <p><label>或者直接粘贴文本：<br /><textarea name="text" placeholder="把文章内容粘贴到这里..."></textarea></label></p>
      <button type="submit" id="submitBtn">开始智能提炼</button>
      <div id="statusBanner" class="status-banner"></div>
    </form>
  </div>
  <div class="result-header">
    <h3>提炼结果（JSON）</h3>
    <button type="button" id="exportCurrentBtn" class="export-btn" disabled>导出 Markdown</button>
  </div>
  <pre id="result">等待提交...</pre>
  <div class="history-header">
    <h3>最近提炼记录</h3>
    <button type="button" id="refreshBtn">刷新记录</button>
  </div>
  <div class="history-toolbar">
    <input type="text" id="searchInput" placeholder="输入标题、摘要、文件名或标签关键词搜索..." />
    <button type="button" id="searchBtn">搜索</button>
    <button type="button" id="resetSearchBtn" class="reset-btn">重置</button>
  </div>
  <div id="activeFilterHint" class="file-hint" style="display:none;"></div>
  <div id="historyList" class="history-list">正在加载历史记录...</div>
  </div>
  <script>
    const MAX_FILE_BYTES = 20 * 1024 * 1024;
    const form = document.getElementById('extractForm');
    const fileInput = document.getElementById('fileInput');
    const clearFileBtn = document.getElementById('clearFileBtn');
    const fileHintEl = document.getElementById('fileHint');
    const statusBannerEl = document.getElementById('statusBanner');
    const resultEl = document.getElementById('result');
    const exportCurrentBtn = document.getElementById('exportCurrentBtn');
    const btn = document.getElementById('submitBtn');
    const historyEl = document.getElementById('historyList');
    const refreshBtn = document.getElementById('refreshBtn');
    const searchInput = document.getElementById('searchInput');
    const searchBtn = document.getElementById('searchBtn');
    const resetSearchBtn = document.getElementById('resetSearchBtn');
    const activeFilterHintEl = document.getElementById('activeFilterHint');
    const authCardEl = document.getElementById('authCard');
    const appContentEl = document.getElementById('appContent');
    const authFormEl = document.getElementById('authForm');
    const tokenInputEl = document.getElementById('tokenInput');
    const authErrorEl = document.getElementById('authError');
    const logoutBtnEl = document.getElementById('logoutBtn');
    let currentQuery = '';
    let currentTag = '';
    let lastInsight = null;
    let lastFilename = '';

    function showAuthView(authRequired, authenticated) {
      if (authRequired && !authenticated) {
        authCardEl.style.display = 'block';
        appContentEl.style.display = 'none';
        logoutBtnEl.style.display = 'none';
      } else {
        authCardEl.style.display = 'none';
        appContentEl.style.display = 'block';
        logoutBtnEl.style.display = authRequired ? 'inline-block' : 'none';
        loadHistory();
      }
    }

    async function checkAuthStatus() {
      try {
        const resp = await fetch('/api/auth/status');
        const data = await resp.json();
        showAuthView(Boolean(data.auth_required), Boolean(data.authenticated));
      } catch (err) {
        showAuthView(false, true);
      }
    }

    authFormEl.addEventListener('submit', async (e) => {
      e.preventDefault();
      authErrorEl.style.display = 'none';
      try {
        const resp = await fetch('/api/auth', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: tokenInputEl.value }),
        });
        const data = await resp.json();
        if (!resp.ok) {
          authErrorEl.textContent = data.detail || '口令错误，请重试。';
          authErrorEl.style.display = 'block';
          return;
        }
        tokenInputEl.value = '';
        showAuthView(true, true);
      } catch (err) {
        authErrorEl.textContent = '验证请求失败：' + err.message;
        authErrorEl.style.display = 'block';
      }
    });

    logoutBtnEl.addEventListener('click', async () => {
      await fetch('/api/logout', { method: 'POST' });
      showAuthView(true, false);
    });

    function toMarkdown(item, fallbackFilename) {
      const title = item.title || fallbackFilename || '文档提炼结果';
      const lines = [`# ${title}`, ''];
      if (item.document_type) lines.push(`- **文档类型**：${item.document_type}`);
      const fname = item.filename || fallbackFilename;
      if (fname) lines.push(`- **来源文件**：${fname}`);
      if (item.tags && item.tags.length) lines.push(`- **标签**：${item.tags.map((t) => `#${t}`).join(' ')}`);
      if (item.created_at) lines.push(`- **生成时间**：${new Date(item.created_at).toLocaleString()}`);
      lines.push('', '## 一句话总结', '', item.one_sentence_summary || '（无）', '');
      if (item.key_points && item.key_points.length) {
        lines.push('## 核心要点', '');
        for (const pt of item.key_points) lines.push(`- ${pt}`);
        lines.push('');
      }
      if (item.action_items && item.action_items.length) {
        lines.push('## 行动项 / 待办', '');
        for (const act of item.action_items) lines.push(`- [ ] ${act}`);
        lines.push('');
      }
      return lines.join('\n');
    }

    function downloadMarkdown(item, fallbackFilename) {
      const md = toMarkdown(item, fallbackFilename);
      const rawName = (item.title || fallbackFilename || 'insight').replace(/[\\/:*?"<>|]/g, '_').slice(0, 60);
      const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${rawName}.md`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }

    exportCurrentBtn.addEventListener('click', () => {
      if (lastInsight) downloadMarkdown(lastInsight, lastFilename);
    });

    function formatBytes(bytes) {
      if (bytes < 1024) return bytes + ' B';
      if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
      return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
    }

    function setBanner(type, text) {
      statusBannerEl.className = 'status-banner status-' + type;
      statusBannerEl.textContent = text;
      statusBannerEl.style.display = 'block';
    }

    function updateFileSelection() {
      const file = fileInput.files && fileInput.files[0];
      if (!file) {
        clearFileBtn.style.display = 'none';
        fileHintEl.style.color = '#4b5563';
        fileHintEl.textContent = '支持 .pdf / .md / .txt，单文件最大 20MB。';
        return;
      }
      clearFileBtn.style.display = 'inline-block';
      if (file.size === 0) {
        fileHintEl.style.color = '#b91c1c';
        fileHintEl.textContent = `已选择空文件「${file.name}」，无法上传提炼。`;
      } else if (file.size > MAX_FILE_BYTES) {
        fileHintEl.style.color = '#b91c1c';
        fileHintEl.textContent = `已选择「${file.name}」（${formatBytes(file.size)}），已超过 20MB 上限，请更换或压缩文件。`;
      } else {
        fileHintEl.style.color = '#047857';
        fileHintEl.textContent = `已就绪待上传：「${file.name}」（${formatBytes(file.size)}），点击「开始智能提炼」后将上传分析。`;
      }
    }

    fileInput.addEventListener('change', updateFileSelection);
    clearFileBtn.addEventListener('click', () => {
      fileInput.value = '';
      updateFileSelection();
      statusBannerEl.style.display = 'none';
    });

    async function loadHistory() {
      try {
        const params = new URLSearchParams();
        if (currentQuery) params.set('q', currentQuery);
        if (currentTag) params.set('tag', currentTag);
        const qs = params.toString();
        if (currentQuery || currentTag) {
          const parts = [];
          if (currentQuery) parts.push(`关键词「${currentQuery}」`);
          if (currentTag) parts.push(`标签 #${currentTag}`);
          activeFilterHintEl.textContent = `当前筛选：${parts.join('，')}`;
          activeFilterHintEl.style.display = 'block';
        } else {
          activeFilterHintEl.style.display = 'none';
        }

        const resp = await fetch('/api/history' + (qs ? '?' + qs : ''));
        if (resp.status === 401) {
          showAuthView(true, false);
          return;
        }
        const data = await resp.json();
        const items = data.items || [];
        historyEl.innerHTML = '';
        if (!items.length) {
          const emptyEl = document.createElement('p');
          emptyEl.className = 'history-meta';
          emptyEl.textContent = (currentQuery || currentTag)
            ? '没有匹配筛选条件的记录，可点击「重置」查看全部。'
            : '暂无历史记录（部署到 Cloud Run 并启用 Firestore 后将自动记录）。';
          historyEl.appendChild(emptyEl);
          return;
        }
        for (const item of items) {
          const card = document.createElement('div');
          card.className = 'history-item';

          const headerRow = document.createElement('div');
          headerRow.className = 'history-actions';

          const titleEl = document.createElement('div');
          titleEl.className = 'history-title';
          titleEl.textContent = item.title || item.filename || '未命名文档';
          headerRow.appendChild(titleEl);

          const actionGroup = document.createElement('div');
          actionGroup.className = 'action-group';

          const exportBtn = document.createElement('button');
          exportBtn.type = 'button';
          exportBtn.className = 'export-btn';
          exportBtn.textContent = '导出 MD';
          exportBtn.addEventListener('click', () => downloadMarkdown(item, item.filename));
          actionGroup.appendChild(exportBtn);

          if (item.gcs_uri && item.id) {
            const dlLink = document.createElement('a');
            dlLink.className = 'download-link';
            dlLink.href = `/api/history/${encodeURIComponent(item.id)}/download`;
            dlLink.textContent = '下载原文件';
            actionGroup.appendChild(dlLink);
          }

          if (item.id) {
            const delBtn = document.createElement('button');
            delBtn.type = 'button';
            delBtn.className = 'delete-btn';
            delBtn.textContent = '删除';
            delBtn.addEventListener('click', async () => {
              if (!confirm(`确定删除「${item.title || item.filename || '该记录'}」吗？关联的云端归档文件也会一并清理。`)) {
                return;
              }
              delBtn.disabled = true;
              try {
                const resp = await fetch(`/api/history/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
                if (!resp.ok) {
                  const errData = await resp.json().catch(() => ({}));
                  alert('删除失败：' + (errData.detail || resp.status));
                  return;
                }
                loadHistory();
              } catch (err) {
                alert('删除请求失败：' + err.message);
              } finally {
                delBtn.disabled = false;
              }
            });
            actionGroup.appendChild(delBtn);
          }

          headerRow.appendChild(actionGroup);

          const metaEl = document.createElement('div');
          metaEl.className = 'history-meta';
          const timeText = item.created_at ? new Date(item.created_at).toLocaleString() : '刚刚';
          const sizeText = item.file_size ? ` · ${formatBytes(item.file_size)}` : '';
          const gcsText = item.gcs_uri ? ' · 已归档至 GCS' : '';
          metaEl.textContent = `${item.document_type || '文档'} · ${item.filename || ''}${sizeText}${gcsText} · ${timeText}`;

          const summaryEl = document.createElement('div');
          summaryEl.className = 'history-summary';
          summaryEl.textContent = item.one_sentence_summary || '';

          const tagsEl = document.createElement('div');
          tagsEl.className = 'history-tags';
          for (const tag of (item.tags || [])) {
            const tagBtn = document.createElement('button');
            tagBtn.type = 'button';
            tagBtn.className = 'tag-btn';
            tagBtn.textContent = `#${tag}`;
            tagBtn.addEventListener('click', () => {
              currentTag = tag;
              loadHistory();
            });
            tagsEl.appendChild(tagBtn);
          }

          card.appendChild(headerRow);
          card.appendChild(metaEl);
          card.appendChild(summaryEl);
          if (tagsEl.childElementCount > 0) card.appendChild(tagsEl);
          historyEl.appendChild(card);
        }
      } catch (err) {
        historyEl.textContent = '历史记录加载失败：' + err.message;
      }
    }

    refreshBtn.addEventListener('click', loadHistory);
    searchBtn.addEventListener('click', () => {
      currentQuery = searchInput.value.trim();
      loadHistory();
    });
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        currentQuery = searchInput.value.trim();
        loadHistory();
      }
    });
    resetSearchBtn.addEventListener('click', () => {
      searchInput.value = '';
      currentQuery = '';
      currentTag = '';
      loadHistory();
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const file = fileInput.files && fileInput.files[0];
      if (file && file.size > MAX_FILE_BYTES) {
        setBanner('err', `文件「${file.name}」超过 20MB 限制，已取消上传。`);
        return;
      }

      btn.disabled = true;
      const targetLabel = file ? `文件「${file.name}」（${formatBytes(file.size)}）` : '粘贴文本';
      setBanner('info', `⏳ 正在上传${targetLabel}并调用 Gemini 分析，请稍候...`);
      resultEl.textContent = '正在调用 Gemini 分析文档，请稍候...';
      try {
        const resp = await fetch('/api/extract', { method: 'POST', body: new FormData(form) });
        const data = await resp.json();
        resultEl.textContent = JSON.stringify(data, null, 2);
        if (resp.ok) {
          lastInsight = data;
          lastFilename = file ? file.name : 'pasted_text.txt';
          exportCurrentBtn.disabled = false;
          const title = data.title ? `（标题：${data.title}）` : '';
          setBanner('ok', `✅ ${targetLabel}上传并提炼成功！${title}`);
          loadHistory();
        } else if (resp.status === 401) {
          showAuthView(true, false);
        } else {
          lastInsight = null;
          exportCurrentBtn.disabled = true;
          setBanner('err', `❌ 上传或提炼失败（HTTP ${resp.status}）：${data.detail || '请检查输入内容'}`);
        }
      } catch (err) {
        setBanner('err', `❌ 网络请求失败：${err.message}`);
        resultEl.textContent = '请求失败：' + err.message;
      } finally {
        btn.disabled = false;
      }
    });

    checkAuthStatus();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """返回极简在线体验页面。"""
    return HTML_PAGE


@app.get("/health")
@app.get("/healthz")
def health_check() -> dict[str, str]:
    """供 Cloud Run 或本地检查服务存活状态。"""
    return {"status": "ok"}


class AuthRequest(BaseModel):
    """访问口令登录请求。"""

    token: str


@app.get("/api/auth/status")
def auth_status(request: Request) -> dict[str, bool]:
    """返回当前是否开启口令保护及请求是否已认证。"""
    return {
        "auth_required": is_auth_enabled(),
        "authenticated": verify_request_auth(request),
    }


@app.post("/api/auth")
def login(payload: AuthRequest, request: Request, response: Response) -> dict[str, bool]:
    """校验访问口令并下发 HttpOnly 会话 Cookie。"""
    if not verify_access_token(payload.token):
        raise HTTPException(status_code=401, detail="访问口令不正确，请重新输入。")

    token = get_access_token()
    if token:
        is_https = (
            request.headers.get("x-forwarded-proto", "").lower() == "https"
            or request.url.scheme == "https"
        )
        response.set_cookie(
            key=COOKIE_NAME,
            value=make_session_token(token),
            httponly=True,
            samesite="lax",
            secure=is_https,
            max_age=7 * 24 * 3600,
        )
    return {"authenticated": True}


@app.post("/api/logout")
def logout(response: Response) -> dict[str, bool]:
    """清除登录会话 Cookie。"""
    response.delete_cookie(COOKIE_NAME)
    return {"authenticated": False}


@app.get("/api/history", dependencies=[Depends(require_auth)])
def history_endpoint(
    limit: int = Query(default=20, ge=1, le=50),
    q: str = Query(default=""),
    tag: str = Query(default=""),
) -> dict[str, list[dict[str, Any]]]:
    """返回最近提炼的文档历史记录，支持关键词与标签筛选。"""
    return {"items": list_recent_insights(limit=limit, q=q, tag=tag)}


@app.get("/api/history/{doc_id}/download", dependencies=[Depends(require_auth)])
def download_history_file(doc_id: str) -> Response:
    """下载指定历史记录关联的 Cloud Storage 原始文档。"""
    item = get_insight(doc_id)
    if not item or not item.get("gcs_uri"):
        raise HTTPException(status_code=404, detail="未找到可下载的归档文件。")

    result = download_source_file(str(item["gcs_uri"]))
    if result is None:
        raise HTTPException(status_code=404, detail="归档文件不存在或存储服务不可用。")

    raw_bytes, content_type = result
    filename = Path(str(item.get("filename") or "document")).name
    encoded_name = quote(filename)
    return Response(
        content=raw_bytes,
        media_type=content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )


@app.delete("/api/history/{doc_id}", dependencies=[Depends(require_auth)])
def delete_history_item(doc_id: str) -> dict[str, Any]:
    """删除指定历史记录，并同步清理关联的 Cloud Storage 归档文件。"""
    item = get_insight(doc_id)
    if not item:
        raise HTTPException(status_code=404, detail="未找到要删除的记录。")

    if item.get("gcs_uri"):
        delete_source_file(str(item["gcs_uri"]))

    if not delete_insight(doc_id):
        raise HTTPException(status_code=500, detail="删除历史记录失败，请稍后重试。")

    return {"deleted": True, "id": doc_id}


@app.post("/api/extract", response_model=DocumentInsight, dependencies=[Depends(require_auth)])
async def extract_endpoint(
    file: UploadFile | None = File(default=None),
    text: str = Form(default=""),
) -> DocumentInsight:
    """接收上传文件或文本并返回结构化文档提炼结果。"""
    if file and file.filename:
        raw_bytes = await file.read()
        filename = file.filename
        source_type = "file"
    elif text.strip():
        raw_bytes = text.encode("utf-8")
        filename = "pasted_text.txt"
        source_type = "text"
    else:
        raise HTTPException(status_code=400, detail="请上传文件或输入文本内容。")

    try:
        insight = extract_document_bytes(data=raw_bytes, filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    gcs_uri = upload_source_file(raw_bytes, filename) if source_type == "file" else None
    save_insight(
        filename=filename,
        insight=insight,
        source_type=source_type,
        file_size=len(raw_bytes),
        gcs_uri=gcs_uri,
    )
    return insight


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run("stage2_cloud_app.main:app", host="0.0.0.0", port=port, reload=True)
