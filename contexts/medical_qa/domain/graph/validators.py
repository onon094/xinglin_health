# -*- coding: utf-8 -*-
"""Cypher 校验器：拦截破坏性语句 + EXPLAIN 校验语法。

安全是医疗/健康系统的红线：普通问答场景只允许只读查询，
任何写操作、过程调用、数据定义语句都必须被拒绝。
"""
import re
from typing import Dict, List, Tuple

from ..port import GraphStore

# 破坏性关键字（词边界匹配，忽略大小写）
FORBIDDEN_KEYWORDS = [
    "DROP", "DELETE", "SET", "CREATE", "MERGE", "REMOVE", "DETACH",
    "CALL", "LOAD", "UNWIND", "FOREACH", "GRANT", "REVOKE", "IMPORT",
]

# 无害但可能被误判的上下文：出现在字符串字面量里（如 'create' 作为普通词）的场景极少，
# 这里用词边界正则即可覆盖绝大多数注入。


class CypherValidator:
    """规则校验（只读约束）+ EXPLAIN 校验（语法合法性）。"""

    def __init__(self, graph: GraphStore):
        self.graph = graph

    def validate(self, cypher: str, schema: Dict = None) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        if not cypher or not cypher.strip():
            return False, ["查询语句为空"]

        upper = cypher.upper()

        # 1. 只读约束：拦截破坏性关键字
        for kw in FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{kw}\b", upper):
                errors.append(f"检测到破坏性关键字 {kw}，问答场景只允许只读查询")

        # 2. 必须以 MATCH 开头
        if not re.search(r"\bMATCH\b", upper):
            errors.append("查询必须以 MATCH 开头")

        # 3. 必须包含 RETURN
        if not re.search(r"\bRETURN\b", upper):
            errors.append("查询必须包含 RETURN")

        # 4. EXPLAIN 校验：让 Neo4j 只规划不执行，验证语句语法
        if not errors:
            try:
                self.graph.explain(cypher)
            except Exception as e:  # noqa: BLE001
                errors.append(f"EXPLAIN 校验失败：{e}")

        return (len(errors) == 0, errors)
