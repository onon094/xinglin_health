# -*- coding: utf-8 -*-
"""应用编排层：NL2Cypher 图谱问答用例。

职责是「产品决策」：主路径用 NL2Cypher，失败/空结果走兜底；
并负责把具体适配器（OpenAILlm / Neo4jGraph）装配进领域服务。
"""
from typing import Dict, Any

from ..domain.graph.nl2cypher import NL2Cypher
from ..domain.port import GraphStore, LLM
from ..fallback.robot import NO_ANSWER_REPLY, fallback_respond, is_greeting
from ..infrastructure.graph import Neo4jGraph
from ..infrastructure.llm import OpenAILlm

MAX_HISTORY = 5  # 会话内保留最近 N 轮问答

REPHRASE_SYSTEM = (
    "你是健康咨询助手。请根据知识图谱查询结果，用自然语言简洁回答用户问题。\n"
    "要求：直接给结论，不要只罗列名词（把\u201c鼻塞；发烧；头痛\u201d说成\u201c感冒常见症状有鼻塞、发烧、头痛等\u201d）；\n"
    "一到两句话，简短；严格依据查询结果，不要编造结果里没有的信息。"
)


class NL2CypherAgent:
    """图谱问答编排：主路径 + LLM 润色 + 兜底 + 会话内多轮记忆。"""

    def __init__(self, llm: LLM = None, graph: GraphStore = None):
        self.llm = llm or OpenAILlm()
        self.graph = graph or Neo4jGraph()
        self.nl2cypher = NL2Cypher(llm=self.llm, graph=self.graph)
        self.history = []  # [(question, answer), ...]，只记图谱成功命中的问答

    def _format_history(self) -> str:
        return "\n".join(f"用户：{q}\n助手：{a}" for q, a in self.history[-MAX_HISTORY:])

    def _rephrase(self, question: str, facts: str, history_text: str) -> str:
        """把图谱返回的实体名列表润色成自然语言。"""
        parts = []
        if history_text:
            parts.append(f"对话历史：\n{history_text}")
        parts.append(f"用户问题：{question}")
        parts.append(f"知识图谱查询结果：{facts}")
        return self.llm.complete(
            REPHRASE_SYSTEM, "\n\n".join(parts), temperature=0.3, max_tokens=256
        )

    def chat(self, question: str) -> Dict[str, Any]:
        """处理一次提问，返回结构化结果（answer / ok / 是否兜底等）。"""
        question = (question or "").strip()
        # 防御：清除可能的代理字符（如管道输入编码错乱产生的 U+DC00 区字符），
        # 否则下游 LLM 请求在 utf-8 序列化时会崩溃。
        question = question.encode("utf-8", "replace").decode("utf-8")
        if not question:
            return {"answer": "请输入您想咨询的问题。", "ok": True, "fallback": True}

        if is_greeting(question):
            return {"answer": fallback_respond(question), "ok": True, "fallback": True}

        history_text = self._format_history()
        result = self.nl2cypher.answer(question, history_text)

        # 主路径成功且有答案
        if result["validated"] and result["answer"]:
            answer = self._rephrase(question, result["answer"], history_text)
            self.history.append((question, answer))
            return {
                "answer": answer,
                "ok": True,
                "fallback": False,
                "cypher": result["cypher"],
                "source": ["knowledge_graph"],
            }

        # 主路径成功但查无结果
        if result["validated"]:
            return {
                "answer": NO_ANSWER_REPLY,
                "ok": True,
                "fallback": True,
                "cypher": result["cypher"],
            }

        # 主路径失败 -> 兜底（不暴露内部错误）
        return {
            "answer": fallback_respond(question),
            "ok": False,
            "fallback": True,
        }

    def close(self):
        self.graph.close()
