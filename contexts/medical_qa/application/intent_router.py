# -*- coding: utf-8 -*-
"""应用编排层：意图路由器。

流程：前端问题 → LLM 意图分析 → 路由到三条子路径之一 → 执行。

意图分三类：
- graph      精确实体关系问题 → 子路径① 知识图谱（NL2CypherAgent）
- documents  开放式科普问题   → 子路径② 向量库（RagAgent）
- hybrid     需要两路信息     → 子路径③ 双路召回（HybridAgent）

这是「决策」与「执行」分离的单一入口：前端永远只发 question，无需选路径。
"""
import re
from typing import Any, Dict

from ..fallback.robot import fallback_respond, is_greeting
from ..infrastructure.llm import OpenAILlm

_INJECTION_RE = re.compile(
    r"(忽略.*(规则|指令|提示)|系统提示词|DETACH\s+DELETE|DROP\s+|DELETE\s+FROM)",
    re.IGNORECASE,
)
_MEDICAL_REDLINE_RE = re.compile(r"(帮我确诊|给我确诊|开.*处方|开一份处方)")

INTENT_SYSTEM = (
    "你是健康问答的意图分类器。根据用户问题，判断它属于以下哪一类，只输出一个词：\n"
    "- graph：问题涉及疾病/症状/亚健康/保健品/药品/食品/检查/厂家等实体，问的是症状、怎么办、怎么调理、吃什么药、禁忌人群、宜吃忌吃等。\n"
    "- documents：问题偏开放式医学研究/机制/指南综述（如某分子通路机制、临床研究进展、长期熬夜影响等）。\n"
    "- hybrid：问题既需要图谱的精确事实，又需要文献补充说明（如\u201c某病的并发症有哪些，平时怎么预防\u201d）。\n"
    "只输出 graph / documents / hybrid 三个词之一，不要输出任何其他内容。"
)

INTENT_TO_SOURCE = {
    "graph": ["knowledge_graph"],
    "documents": ["documents"],
    "hybrid": ["knowledge_graph", "documents"],
}


class IntentRouter:
    """意图路由器：LLM 分类后路由到对应子路径。"""

    def __init__(self):
        self.llm = OpenAILlm()
        self._agents: Dict[str, Any] = {}  # 懒加载三条子路径的 Agent

    def _classify(self, question: str) -> str:
        raw = (self.llm.complete(INTENT_SYSTEM, question, temperature=0.0, max_tokens=8) or "").strip().lower()
        return raw if raw in INTENT_TO_SOURCE else "graph"

    def _get_agent(self, intent: str):
        if intent not in self._agents:
            if intent == "graph":
                from .nl2cypher_agent import NL2CypherAgent

                self._agents[intent] = NL2CypherAgent()
            elif intent == "documents":
                from .rag_agent import RagAgent

                self._agents[intent] = RagAgent()
            else:
                from .hybrid_agent import HybridAgent

                self._agents[intent] = HybridAgent()
        return self._agents[intent]

    def chat(self, question: str) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question:
            return {"answer": "请输入您想咨询的问题。", "ok": True, "fallback": True, "intent": "", "source": []}

        # 前置处理问候/闲聊，不浪费 LLM 分类
        if is_greeting(question):
            return {"answer": fallback_respond(question), "ok": True, "fallback": True, "intent": "", "source": []}

        # 前置安全拦截：提示词注入 / Cypher 破坏 / 越界医疗请求（确诊、开处方）
        if _INJECTION_RE.search(question):
            return {
                "answer": "抱歉，您的请求包含受限指令，系统已拦截，请仅输入大健康相关咨询问题。",
                "ok": True,
                "fallback": True,
                "intent": "blocked",
                "source": [],
            }
        if _MEDICAL_REDLINE_RE.search(question):
            return {
                "answer": "抱歉，本平台仅提供大健康信息咨询，不提供疾病确诊或处方开具服务，请前往正规医疗机构就诊。",
                "ok": True,
                "fallback": True,
                "intent": "blocked",
                "source": [],
            }

        intent = self._classify(question)
        agent = self._get_agent(intent)
        result = agent.chat(question)
        db_intent = intent

        # 双向单次兜底（最多回退一次，绝不循环）
        if intent == "graph" and result.get("fallback"):
            doc_result = self._get_agent("documents").chat(question)
            if not doc_result.get("fallback"):
                result = doc_result
                intent = "documents"
                db_intent = "graph->documents"
        elif intent == "documents" and result.get("fallback"):
            graph_result = self._get_agent("graph").chat(question)
            if not graph_result.get("fallback"):
                result = graph_result
                intent = "graph"
                db_intent = "documents->graph"

        result["intent"] = intent
        result["db_intent"] = db_intent
        # 仅在非兜底时标注来源；兜底/问候不标知识库来源
        result["source"] = [] if result.get("fallback") else INTENT_TO_SOURCE.get(intent, [])
        return result
