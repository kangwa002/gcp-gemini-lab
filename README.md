# gcp-gemini-lab：Google Cloud + Gemini 实战实验室（场景 A：文档/PDF 智能提炼器）

## 1. 为什么叫 `gcp-gemini-lab`？
- **`gcp`**：Google Cloud Platform（谷歌云平台，使用你的 \$300 免费试用赠金）。
- **`gemini`**：Gemini 大模型 API（使用 Google AI Studio 免费层 API Key）。
- **`lab`**：Laboratory（实验室，用来边学边跑通从本地脚本到云端服务的完整流程）。

---

## 2. 密钥安全说明（非常重要）
- **`.gitignore` 不是放 Key 的文件**，而是告诉 Git「上传代码时自动跳过哪些敏感文件」。本项目的 `.gitignore` 与 `.gcloudignore` 已自动屏蔽 `.env` 和 `My_Key/`。
- **`.env` 才是本地程序读取 Key 的文件**：请把 `.env.example` 复制为 `.env` 并填入你的真实 Key。
- **建议把 `My_Key/` 移出本仓库目录**（例如移到外层的 `E:\AI\Antigravity_Project\_secrets\My_Key\`），实现物理隔离，避免任何误打包或误提交。

---

## 3. 目录结构
- `extractor.py`：核心模块（调用 `google-genai` SDK，支持 `.txt` / `.md` / `.pdf` 原生读取 + Pydantic 结构化 JSON 输出，内置 429/503 自动降级）。
- `stage1_local_gemini/01_doc_extractor.py`：第 1 阶段本地命令行工具，用于快速测试文章或 PDF 提炼。
- `stage1_local_gemini/sample_doc.md`：内置示例文档。
- `stage2_cloud_app/main.py`：第 2/3 阶段 FastAPI Web 服务（上传/粘贴提炼、状态反馈、历史检索、导出 Markdown、删除记录与登录界面）。
- `stage2_cloud_app/auth.py`：轻量级 `ACCESS_TOKEN` 访问口令鉴权模块（支持 `HttpOnly` 签名 Cookie 与 `X-Access-Token` 请求头）。
- `stage2_cloud_app/history_store.py`：Firestore 提炼历史持久化与关键词/标签检索模块（本地无凭据自动降级）。
- `stage2_cloud_app/file_store.py`：Cloud Storage 原始文档归档、下载与删除模块（未配置桶名自动降级）。
- `Dockerfile`：供 Cloud Run / Cloud Build 构建运行使用（本地无需安装 Docker）。
- `cloudbuild.yaml`：GitHub `main` 分支推送自动构建并发布到 Cloud Run 的 CI/CD 配置。

---

## 4. 第 1 阶段：本地快速跑通（约 5 分钟）

### 4.1 创建虚拟环境并安装依赖
在项目根目录 `E:\AI\Antigravity_Project\gcp-gemini-lab` 打开终端执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4.2 配置本地 `.env`
```powershell
Copy-Item .env.example .env
```
然后打开 `.env`，把其中的 `GEMINI_API_KEY` 替换为你自己的免费 Key（可用 `gemini-3.5-flash-lite` 或 `gemini-3.8-flash`）。

### 4.3 运行测试
```powershell
# 测试内置示例文档
python stage1_local_gemini\01_doc_extractor.py

# 测试你自己的 PDF 并保存 JSON 结果到 outputs/
python stage1_local_gemini\01_doc_extractor.py --file "你的文档路径.pdf" --save

# 本地预览 Web 页面（本地未配置 GCP 凭据时会自动跳过 Firestore/GCS；未设置 ACCESS_TOKEN 时跳过登录）
uvicorn stage2_cloud_app.main:app --reload --port 8080
```

---

## 5. 第 2 阶段：部署到 Google Cloud Run（`gcloud` CLI + Secret Manager）

- **目标项目**：`project-5bd55a68-5d60-4c07-902`（区域 `asia-east1`）
- **线上服务地址**：https://gcp-gemini-lab-640776394285.asia-east1.run.app （健康检查：`/health`）

1. 安装并初始化 [Google Cloud CLI](https://cloud.google.com/sdk/docs/install)：
   ```powershell
   winget install Google.CloudSDK
   gcloud auth login
   gcloud config set project project-5bd55a68-5d60-4c07-902
   ```
2. 启用所需服务 API：
   ```powershell
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com firestore.googleapis.com storage.googleapis.com
   ```
3. 使用 Secret Manager 托管 `GEMINI_API_KEY` 与 `ACCESS_TOKEN`（访问口令），并授权默认服务账号 `roles/secretmanager.secretAccessor`。

---

## 6. 第 3 阶段：云原生生态与 CI/CD 完整能力

- **Firestore 持久化与检索**：在 `asia-east1` 创建 Native 模式免费层数据库，自动保存每次提炼的结构化结果，支持按关键词 `q` 与标签 `tag` 检索。
- **Cloud Storage 原文件归档**：上传的文件自动归档至 `gs://gcp-gemini-lab-uploads-640776394285/uploads/YYYY/MM/...`，支持从历史卡片直接下载原文件。
- **删除与导出**：支持一键导出 Markdown 笔记（`.md`），以及删除历史记录时同步清理 Firestore 与 GCS 原文件。
- **访问口令保护**：通过 `ACCESS_TOKEN` Secret 保护上传、检索、下载与删除接口，未解锁返回 `401`。
- **预算提醒**：在 GCP 结算控制台配置 `\$5` 预算提醒，配合免费层防止意外超支。
- **GitHub CI/CD 自动部署**：已绑定 GitHub 仓库 `kangwa002/gcp-gemini-lab` 的 `main` 分支，推送代码后 Cloud Build 自动按 `cloudbuild.yaml` 构建镜像并发布到 Cloud Run。

手动触发一次部署的完整命令参考：
```powershell
gcloud run deploy gcp-gemini-lab --source . --region asia-east1 --allow-unauthenticated --set-secrets="GEMINI_API_KEY=GEMINI_API_KEY:latest,ACCESS_TOKEN=ACCESS_TOKEN:latest" --set-env-vars="GCS_BUCKET_NAME=gcp-gemini-lab-uploads-640776394285"
```
