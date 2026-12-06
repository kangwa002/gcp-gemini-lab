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
- `extractor.py`：核心模块（调用 `google-genai` SDK，支持 `.txt` / `.md` / `.pdf` 原生读取 + 结构化 JSON 输出）。
- `stage1_local_gemini/01_doc_extractor.py`：第 1 阶段本地命令行工具，用于快速测试文章或 PDF 提炼。
- `stage1_local_gemini/sample_doc.md`：内置示例文档。
- `stage2_cloud_app/main.py`：第 2 阶段 FastAPI Web 服务（带网页上传界面）。
- `Dockerfile`：供第 2 阶段 Cloud Run 云端自动构建运行使用（本地无需安装 Docker）。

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
然后打开 `.env`，把其中的 `GEMINI_API_KEY` 替换为你自己的免费 Key（可用 `gemini-3.8-flash` 或 `gemini-4-hydrogen`）。

### 4.3 运行测试
```powershell
# 测试内置示例文档
python stage1_local_gemini\01_doc_extractor.py

# 测试你自己的 PDF 并保存 JSON 结果到 outputs/
python stage1_local_gemini\01_doc_extractor.py --file "你的文档路径.pdf" --save
```

---

## 5. 第 2 阶段：部署到 Google Cloud Run（采用方式 A：`gcloud` CLI）

第 1 阶段跑通后，再按以下步骤上云（默认使用你的 **`My First Project`**）：

1. 在本机安装 [Google Cloud CLI](https://cloud.google.com/sdk/docs/install)。
2. 初始化并绑定 `My First Project`（需要选择它的 Project ID）：
   ```powershell
   gcloud init
   ```
3. 先在本地预览 Web 页面：
   ```powershell
   uvicorn stage2_cloud_app.main:app --reload --port 8080
   ```
4. 后续我们将使用 Secret Manager 托管 `GEMINI_API_KEY`，并通过 `gcloud run deploy --source .` 一键完成云端构建与发布。
