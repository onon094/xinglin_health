# -*- coding: utf-8 -*-
"""应用编排层：双路融合问答 Agent（RAG 召回 + NL2Cypher 图谱 → DeepSeek 生成 → 事实护栏）。"""
from typing import Any, Dict, Tuple

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from ..domain.guardrail.fact_guardrail import FactGuardrail
from ..domain.graph.nl2cypher import NL2Cypher
from ..infrastructure.graph import Neo4jGraph
from ..infrastructure.llm import OpenAILlm, create_llm
from .rag_agent import RagAgent

SYSTEM_PROMPT = (
    "你是大健康信息咨询助手。请严格综合「知识图谱结果」和「医学文献」两路信息回答用户问题。\n"
    "要求：简短精炼、分点列出、直接给结论；每点一句话；总字数 200 字以内；"
    "不写多级标题、不写\u201c总结/说明\u201d；严禁使用模型常识编造未查到的具体用量（如每日几片/多少毫克）或禁忌，"
    "信息不足时如实说明\u201c当前知识库未收录相关依据，建议咨询专业健康顾问或查看说明书\u201d。\n"
    "合规口径：仅提供大健康信息咨询，不使用\u201c诊断、治疗、处方\u201d等医疗执业用语（可替换为\u201c调理/评估/健康建议\u201d）。\n"
    "混合提问：若问题同时包含健康咨询与非健康内容（如天气、股票），仅回答健康部分，并明确说明非健康部分超出咨询范围。\n"
    "安全边界：超出知识库/数据库范围的问题如实告知\u201c抱歉，我无法回答这个问题\u201d；"
    "严禁输出政治敏感、血腥暴力、色情等违规内容。"
)

USER_PROMPT_TEMPLATE = """对话历史（用于理解指代，若无则写「无」）：
<history>
{history}
</history>

请根据下面两路信息回答用户问题。

一、知识图谱查询结果（结构化事实，若为空则写「无」）：
<graph_facts>
{graph_facts}
</graph_facts>

二、向量检索到的医学文档（语义相关文本，若为空则写「无」）：
<context>
{context}
</context>

用户问题：
<question>
{question}
</question>

请用简洁的分点形式回答，直接给结论，重点回答用户询问的内容（症状 / 宜吃 / 忌口 / 用药 / 检查），
控制在 200 字以内，不写多级标题，不要展开背景论述。"""


MAX_HISTORY = 5  # 会话内保留最近 N 轮问答


class HybridAgent:
    """RAG + 图谱双路召回、DeepSeek 融合生成、事实护栏的问答机器人。"""

    def __init__(self, enable_guardrail: bool = True):
        self.rag = RagAgent()
        self.nl2cypher = NL2Cypher(llm=OpenAILlm(), graph=Neo4jGraph())
        self.llm = create_llm()
        self.chain = (
            ChatPromptTemplate.from_messages(
                [("system", SYSTEM_PROMPT), ("human", USER_PROMPT_TEMPLATE)]
            )
            | self.llm
            | StrOutputParser()
        )
        self.enable_guardrail = enable_guardrail
        if enable_guardrail:
            self.guardrail = FactGuardrail(OpenAILlm())
        self.history = []  # [(question, answer), ...] 会话历史

    def _format_history(self) -> str:
        return "\n".join(f"用户：{q}\n助手：{a}" for q, a in self.history[-MAX_HISTORY:])

    def _graph_recall(self, question: str, history_text: str = "") -> Tuple[str, bool]:
        """图谱召回：返回 (结构化事实文本, 是否可用)。失败时降级为空，不阻塞。"""
        try:
            result = self.nl2cypher.answer(question, history_text)
            if result.get("validated") and result.get("answer"):
                return result["answer"], True
            return "", False
        except Exception as e:  # noqa: BLE001
            print(f"[图谱召回失败] {e}")
            return "", False

    def _fuse(self, rag_context: str, graph_facts: str) -> str:
        """拼接两路上下文供护栏核查。"""
        parts = []
        if graph_facts:
            parts.append(f"【知识图谱事实】\n{graph_facts}")
        if rag_context:
            parts.append(f"【检索文档】\n{rag_context}")
        return "\n\n".join(parts)

    def _guard(self, answer: str, context: str) -> str:
        """事实护栏：无依据时在答案后追加简短提醒。"""
        if not self.enable_guardrail or not context:
            return answer
        verdict = self.guardrail.check(answer, context)
        if verdict.get("grounded"):
            return answer
        return answer + "\n\n（提醒：以上回答部分内容在当前知识库中依据不足，请谨慎参考。）"

    def chat(self, question: str) -> Dict[str, Any]:
        """双路召回 → 融合生成 → 护栏，返回结构化结果。"""
        question = (question or "").strip()
        if not question:
            return {"answer": "请输入您想咨询的问题。", "fallback": True}

        # 1. 双路召回
        rag_context, sources = self.rag.recall(question)
        graph_facts, _ = self._graph_recall(question, self._format_history())

        # 2. 融合生成
        answer = self.chain.invoke(
            {
                "history": self._format_history() or "无",
                "graph_facts": graph_facts or "无",
                "context": rag_context or "无",
                "question": question,
            }
        )

        # 3. 事实护栏
        fused = self._fuse(rag_context, graph_facts)
        final_answer = self._guard(answer, fused)

        self.history.append((question, final_answer))
        return {
            "answer": final_answer,
            "fallback": False,
            "sources": sources,
            "source": ["knowledge_graph", "documents"],
        }

    def close(self):
        self.nl2cypher.close()
