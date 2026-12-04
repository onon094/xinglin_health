# -*- coding: utf-8 -*-
"""杏林大健康 AI 问答系统 —— 程序入口。

用法：
    python main.py                    # 默认知识图谱问答 CLI
    python main.py --mode nl2cypher   # 知识图谱问答
    python main.py --mode rag         # 医学文献 RAG 问答
    python main.py --mode hybrid      # 双路召回融合
    python main.py --mode web         # FastAPI Web 服务
"""
import argparse

MODE_HELP = {
    "nl2cypher": "知识图谱问答（NL2Cypher）",
    "rag": "医学文献向量检索问答（RAG）",
    "hybrid": "双路召回融合（图谱+文献）",
    "web": "FastAPI Web 服务",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="杏林大健康 AI 问答系统")
    parser.add_argument(
        "--mode", default="nl2cypher", choices=list(MODE_HELP.keys()),
        help="运行模式（默认 nl2cypher）",
    )
    args = parser.parse_args()

    if args.mode == "nl2cypher":
        from contexts.medical_qa.interfaces.cli import run_cli

        run_cli()
    elif args.mode == "rag":
        from contexts.medical_qa.interfaces.cli import run_rag_cli

        run_rag_cli()
    elif args.mode == "hybrid":
        from contexts.medical_qa.interfaces.cli import run_hybrid_cli

        run_hybrid_cli()
    elif args.mode == "web":
        import uvicorn

        from contexts.medical_qa.interfaces.web import app

        uvicorn.run(app, host="0.0.0.0", port=8000)
    else:
        print(f"模式 {args.mode}（{MODE_HELP[args.mode]}）尚未实现。")


if __name__ == "__main__":
    main()
