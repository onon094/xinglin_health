# -*- coding: utf-8 -*-
"""兜底回答：主链路失败或无法回答时的降级处理。

只提供安全、友好的提示，绝不暴露内部技术错误（符合 NFR-USE-04）。
后续可接入 Qwen 旧流水线做更强的兜底。
"""
from typing import Set

GREETING_REPLY = (
    "您好，我是健康咨询助手。我可以帮您查询亚健康相关信息，"
    "例如症状、饮食建议、常用药品、相关检查等，请问有什么可以帮您？"
)

NO_ANSWER_REPLY = (
    "抱歉，我在现有知识库中没有找到与您问题直接相关的信息，"
    "建议您换个方式描述，或咨询专业健康顾问获取更可靠的解答。"
)

GENERIC_FALLBACK = (
    "抱歉，我暂时无法准确回答这个问题。"
    "建议您换个方式描述，或咨询专业健康顾问获取更可靠的解答。"
)

GREETINGS: Set[str] = {
    "你好", "您好", "你好呀", "嗨", "hello", "hi", "在吗", "在不在",
    "早上好", "下午好", "晚上好",
}


def is_greeting(question: str) -> bool:
    return question.strip().lower() in GREETINGS


def fallback_respond(question: str) -> str:
    """根据问题类型返回兜底回复。"""
    if is_greeting(question):
        return GREETING_REPLY
    return GENERIC_FALLBACK
