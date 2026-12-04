# -*- coding: utf-8 -*-
"""接口层：命令行交互入口（通用，支持不同问答 Agent）。"""
import sys
from typing import Any


def _setup_console_encoding() -> None:
    """Windows 下仅重配 stdout 为 UTF-8（errors=replace 防打印崩溃）。"""
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


# 全角字符 -> 半角（用于退出命令判断，兼容中文输入法下敲出的全角字母/数字）
_FULLWIDTH_TO_HALFWIDTH = str.maketrans(
    "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ"
    "０１２３４５６７８９",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789",
)


def _normalize(s: str) -> str:
    """归一化输入：全角空格转半角、全角字母转半角、去首尾空白、转小写。"""
    return s.replace("\u3000", " ").translate(_FULLWIDTH_TO_HALFWIDTH).strip().lower()


def run_interactive(agent: Any, title: str) -> None:
    """通用交互循环：调用 agent.chat(question) 返回 {"answer": ...}。"""
    _setup_console_encoding()
    print("=" * 40)
    print(title)
    print("输入问题即可查询，输入 exit / quit 退出")
    print("=" * 40)
    try:
        while True:
            try:
                raw = input("\n>>> ")
            except (EOFError, KeyboardInterrupt):
                break
            if _normalize(raw) in ("exit", "quit", "退出"):
                break
            question = raw.strip()
            if not question:
                continue
            try:
                result = agent.chat(question)
                print(f"\n{result['answer']}")
            except Exception:  # noqa: BLE001
                print("\n抱歉，系统暂时无法处理该问题，请稍后再试。")
    finally:
        close = getattr(agent, "close", None)
        if callable(close):
            close()
    print("再见！")


def run_cli() -> None:
    """图谱问答模式入口。"""
    from ..application.nl2cypher_agent import NL2CypherAgent

    run_interactive(NL2CypherAgent(), "杏林大健康 AI 问答系统（知识图谱问答模式）")


def run_rag_cli() -> None:
    """RAG 文献问答模式入口。"""
    from ..application.rag_agent import RagAgent

    run_interactive(RagAgent(), "杏林大健康 AI 问答系统（医学文献 RAG 模式）")


def run_hybrid_cli() -> None:
    """双路召回融合模式入口。"""
    from ..application.hybrid_agent import HybridAgent

    run_interactive(HybridAgent(), "杏林大健康 AI 问答系统（双路召回融合模式）")


if __name__ == "__main__":
    run_cli()
