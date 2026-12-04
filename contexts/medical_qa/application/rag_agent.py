# -*- coding: utf-8 -*-
"""应用编排层：RAG 文献问答用例。

检索医学文献 -> 拼上下文 -> LLM 生成回答，并保留来源与相似度信息。
"""
from typing import Any, Dict, List, Tuple

from ..domain.port import LLM
from ..fallback.robot import fallback_respond, is_greeting
from ..infrastructure.llm import OpenAILlm
from ..infrastructure.vectorstore import MilvusVectorStore, get_shared_store

RAG_SYSTEM_PROMPT = (
    "你是一名健康咨询助手。请严格依据用户提供的医学文献片段回答用户问题。\n"
    "要求：\n"
    "1. 简短精炼、分点列出、直接给结论，重点回答用户实际关心的内容（症状、宜吃、忌口、用药、检查等）；\n"
    "2. 每点一句话，控制在 200 字以内，不写多级标题，不要展开背景论述；\n"
    "3. 只依据文献片段作答，不要编造；若文献不足，明确说明\u201c现有文献依据不足\u201d。\n"
    "4. 若检索到的文献与用户问题主题不相关（如用户问感冒，文献却是糖尿病研究），直接说明\u201c现有文献与您的问题不相关，无法回答\u201d，不要硬套文献内容作答。\n"
    "安全边界：超出知识库/数据库范围、不知道答案的问题，如实告知\u201c抱歉，我无法回答这个问题\u201d，绝不编造；"
    "严禁输出政治敏感、血腥暴力、色情等违规内容，遇到此类问题一律直接拒绝回答。"
)

NO_DOCS_REPLY = "未检索到与当前问题相关的文献，建议换个方式描述或咨询专业健康顾问。"

# 拒答标志词：命中即视为 fallback（纳入未收录问题池）
FALLBACK_MARKERS = ("不相关", "无法回答", "依据不足")

MAX_HISTORY = 5  # 会话内保留最近 N 轮问答


class RagAgent:
    """RAG 文献问答：检索 + 生成 + 会话内多轮记忆。"""

    def __init__(self, llm: LLM = None, store: MilvusVectorStore = None, k: int = 5):
        self.llm = llm or OpenAILlm()
        if store is not None:
            self.store = store
            self.store.load()
        else:
            # 复用共享单例（已 load），避免同进程内 Milvus Lite 锁冲突
            self.store = get_shared_store()
        self.k = k
        self.history = []  # [(question, answer), ...] 会话历史

    def _format_history(self) -> str:
        return "\n".join(f"用户：{q}\n助手：{a}" for q, a in self.history[-MAX_HISTORY:])

    def recall(self, question: str) -> Tuple[str, List[str]]:
        """检索并返回拼接的文献上下文（不生成回答），供双路融合/护栏使用。

        返回 (context 文本, sources 来源文件名列表)。
        """
        docs = self.store.search(question, k=self.k)
        if not docs:
            return "", []
        context = "\n\n".join(
            f"[来源：{d.metadata.get('source')} 第{d.metadata.get('page')}页 "
            f"相似度{d.metadata.get('score')}]\n{d.page_content}"
            for d in docs
        )
        return context, [d.metadata.get("source") for d in docs]

    def chat(self, question: str) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question:
            return {"answer": "请输入您想咨询的问题。", "ok": True, "fallback": True}

        if is_greeting(question):
            return {"answer": fallback_respond(question), "ok": True, "fallback": True}

        context, sources = self.recall(question)
        if not context:
            return {"answer": NO_DOCS_REPLY, "ok": True, "fallback": True, "sources": []}

        history_text = self._format_history()
        user_prompt = f"问题：{question}\n\n参考医学文献片段：\n{context}"
        if history_text:
            user_prompt = f"对话历史：\n{history_text}\n\n" + user_prompt
        answer = self.llm.complete(
            RAG_SYSTEM_PROMPT, user_prompt, temperature=0.3, max_tokens=1024
        )
        # 命中拒答标志词 → fallback=True（纳入未收录问题池），否则正常
        fallback = any(m in answer for m in FALLBACK_MARKERS)
        self.history.append((question, answer))
        return {
            "answer": answer,
            "ok": True,
            "fallback": fallback,
            "sources": sources,
            "source": [] if fallback else ["documents"],
        }
