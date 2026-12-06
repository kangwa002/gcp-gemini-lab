# Cloud Run 与 Gemini 多模态实践简报

## 为什么选择 Serverless（无服务器）起步？
对于个人开发者和小型项目，传统虚拟机（VM）需要自己安装操作系统更新、配置防火墙和进程守护，即使半夜没人访问也要按小时付费。而 **Google Cloud Run** 允许你只提交一份容器化的 Web 代码，系统会在有请求时自动拉起实例，没请求时自动缩容到 0。

## 为什么搭配 Google AI Studio 免费 API？
在学习阶段，通过 Google AI Studio 申请的免费 Gemini API Key 可以零成本体验：
1. **原生多模态理解**：直接把 PDF 论文、扫描件或长文交给模型，不需要自己维护复杂的 OCR 或 PDF 解析管线。
2. **结构化输出（Structured Outputs）**：让模型严格按照 Pydantic Schema 返回 JSON，方便直接存入 Firestore 数据库或展示在前端网页上。

## 建议的下一步
- 先在本地运行 `stage1_local_gemini/01_doc_extractor.py` 验证模型输出质量。
- 准备就绪后，安装 `gcloud` CLI，把 `stage2_cloud_app` 部署到 Cloud Run。
- 后续将 API Key 迁移到 Google Cloud Secret Manager，避免任何本地密钥文件暴露。
