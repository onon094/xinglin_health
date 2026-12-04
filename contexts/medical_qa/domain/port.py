# -*- coding: utf-8 -*-
"""领域层端口（Ports）。

定义领域层所需的抽象接口（Protocol），由基础设施层的适配器实现，
从而把依赖方向从「领域 -> 基础设施」倒置为「基础设施 -> 领域」。

使用 typing.Protocol 是「隐式抽象」：只要适配器实现了对应方法，
即可视为满足该端口，无需显式继承。
"""
from typing import Any, Dict, List, Protocol


class LLM(Protocol):
    """LLM 端口：领域层需要的文本补全能力。"""

    def complete(
        self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 2048
    ) -> str:
        ...


class GraphStore(Protocol):
    """图存储端口：领域层需要的 Cypher 查询/写入与只读校验能力。"""

    def query(self, cypher: str, params: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        ...

    def write(self, cypher: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        ...

    def explain(self, cypher: str) -> None:
        ...

    def close(self) -> None:
        ...
