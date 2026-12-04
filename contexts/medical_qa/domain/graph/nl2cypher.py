# -*- coding: utf-8 -*-
"""NL2Cypher 核心：用大模型把自然语言转成 Cypher，并做「生成 -> 校验 -> 执行 -> 格式化」全流程。

只依赖领域端口（LLM / GraphStore），不碰基础设施层具体实现，依赖倒置成立。
"""
from typing import Any, Dict, List, Tuple

from ..port import GraphStore, LLM
from .prompts import create_system_prompt, create_user_prompt
from .schemas import MEDICAL_GRAPH_SCHEMA, format_schema
from .validators import CypherValidator


def _strip_code_fence(text: str) -> str:
    """清理 LLM 可能输出的 markdown 代码块包裹。"""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("cypher"):
            t = t[6:]
        t = t.strip()
    return t


def format_results(results: List[Dict[str, Any]], limit: int = 10) -> str:
    """把 Neo4j 原始记录格式化成一段可读文本（通用，不依赖具体别名）。"""
    if not results:
        return ""

    singles: List[str] = []
    grouped: Dict[str, List[str]] = {}
    group_order: List[str] = []

    for record in results:
        parts: List[str] = []
        for v in record.values():
            if isinstance(v, str) and v.strip():
                parts.append(v.strip())
            elif isinstance(v, (list, tuple)):
                parts.extend(x.strip() for x in v if isinstance(x, str) and x.strip())
            elif isinstance(v, dict):
                # 节点对象：优先取 name，其次 desc
                for key in ("name", "desc"):
                    if isinstance(v.get(key), str) and v[key].strip():
                        parts.append(v[key].strip())
                        break
        if not parts:
            continue
        if len(parts) == 1:
            if parts[0] not in singles:
                singles.append(parts[0])
        else:
            # 多列结果（如 药名 + 厂商）按主值分组聚合，避免单一主值占满前 N 条
            key = parts[0]
            if key not in grouped:
                grouped[key] = []
                group_order.append(key)
            for sub in parts[1:]:
                if sub not in grouped[key]:
                    grouped[key].append(sub)

    values: List[str] = list(singles)
    for key in group_order:
        subs = grouped[key]
        values.append(f"{key}（{'、'.join(subs[:5])}{'等' if len(subs) > 5 else ''}）")

    return "；".join(values[:limit])


class NL2Cypher:
    """图谱子领域的核心业务能力：自然语言 -> Cypher -> 校验 -> 执行 -> 格式化。"""

    def __init__(self, llm: LLM, graph: GraphStore):
        self.llm = llm
        self.graph = graph
        self.validator = CypherValidator(self.graph)

    def generate_cypher(self, natural_language: str, history_text: str = "") -> str:
        """LLM 生成 Cypher 查询（可带对话历史帮助理解指代）。"""
        system_prompt = create_system_prompt(format_schema(MEDICAL_GRAPH_SCHEMA))
        raw = self.llm.complete(
            system_prompt,
            create_user_prompt(natural_language, history_text),
            temperature=0.1,
            max_tokens=2048,
        )
        return _strip_code_fence(raw)

    def validate(self, cypher_query: str) -> Tuple[bool, List[str]]:
        return self.validator.validate(cypher_query, MEDICAL_GRAPH_SCHEMA)

    def execute(self, cypher_query: str) -> List[Dict[str, Any]]:
        return self.graph.query(cypher_query)

    def answer(self, natural_language: str, history_text: str = "") -> Dict[str, Any]:
        """完整 NL2Cypher 流程：生成 -> 校验 -> 执行 -> 格式化。"""
        cypher = self.generate_cypher(natural_language, history_text)
        is_valid, errors = self.validate(cypher)

        results: List[Dict[str, Any]] = []
        if is_valid:
            try:
                results = self.execute(cypher)
            except Exception as e:  # noqa: BLE001
                errors.append(f"执行失败：{e}")
                is_valid = False

        return {
            "cypher": cypher,
            "validated": is_valid,
            "errors": errors,
            "results": results,
            "answer": format_results(results),
        }

    def close(self):
        self.graph.close()
