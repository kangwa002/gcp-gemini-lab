"""第 1 阶段实战脚本：在本地使用免费 Gemini API 提炼文章或 PDF 文档要点。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from extractor import DocumentInsight, extract_document_file  # noqa: E402

DEFAULT_SAMPLE = Path(__file__).resolve().parent / "sample_doc.md"


def _print_report(insight: DocumentInsight, source_path: Path) -> None:
    """在终端以易读的中文格式打印提炼结果。"""
    print("=" * 60)
    print(f"来源文件：{source_path.name}")
    print(f"文档标题：{insight.title}")
    print(f"文档类型：{insight.document_type}")
    print(f"核心摘要：{insight.one_sentence_summary}")
    print("\n关键要点：")
    for idx, point in enumerate(insight.key_points, start=1):
        print(f"  {idx}. {point}")
    print(f"\n分类标签：{', '.join(insight.tags)}")
    if insight.action_items:
        print("\n建议/待办事项：")
        for item in insight.action_items:
            print(f"  - {item}")
    print("=" * 60)


def main() -> int:
    """解析命令行参数并执行本地文档智能提炼。"""
    parser = argparse.ArgumentParser(description="场景 A：文档/PDF 智能提炼器（本地第 1 站）")
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_SAMPLE,
        help="要提炼的文档路径（支持 .txt / .md / .pdf，默认使用示例文档）",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="可选：覆盖 .env 中的 GEMINI_MODEL（如 gemini-3.8-flash 或 gemini-4-hydrogen）",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="将结构化 JSON 结果保存到 outputs/ 目录",
    )
    args = parser.parse_args()

    try:
        insight = extract_document_file(args.file, model=args.model)
    except Exception as exc:
        print(f"[运行失败] {exc}", file=sys.stderr)
        return 1

    _print_report(insight, args.file)

    if args.save:
        out_dir = PROJECT_ROOT / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"{args.file.stem}_insight.json"
        out_file.write_text(insight.model_dump_json(indent=2), encoding="utf-8")
        print(f"\n结构化 JSON 已保存至：{out_file}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
