# -*- coding: utf-8 -*-
"""在线测试台：按 mode 调对应问答路径，方便 4 条路径对比。"""
from typing import Any, Dict

VALID_MODES = ("nl2cypher", "rag", "hybrid", "router")

_agents: Dict[str, Any] = {}


def get_agent(mode: str):
    if mode not in VALID_MODES:
        raise ValueError(f"未知 mode：{mode}，允许：{'、'.join(VALID_MODES)}")
    if mode not in _agents:
        if mode == "nl2cypher":
            from ..application.nl2cypher_agent import NL2CypherAgent

            _agents[mode] = NL2CypherAgent()
        elif mode == "rag":
            from ..application.rag_agent import RagAgent

            _agents[mode] = RagAgent()
        elif mode == "hybrid":
            from ..application.hybrid_agent import HybridAgent

            _agents[mode] = HybridAgent()
        else:
            from ..application.intent_router import IntentRouter

            _agents[mode] = IntentRouter()
    return _agents[mode]


def _clear_history(agent: Any) -> None:
    """清空会话历史，保证测试台每次是独立单轮对比。"""
    if hasattr(agent, "history"):
        agent.history = []
    if hasattr(agent, "_agents"):
        for sub in agent._agents.values():
            if hasattr(sub, "history"):
                sub.history = []


def run_test(question: str, mode: str) -> Dict[str, Any]:
    agent = get_agent(mode)
    _clear_history(agent)
    result = agent.chat(question)
    return {
        "answer": result.get("answer", ""),
        "ok": result.get("ok", True),
        "fallback": result.get("fallback", False),
        "mode": mode,
        "intent": result.get("intent", ""),
        "source": result.get("source", []),
    }
