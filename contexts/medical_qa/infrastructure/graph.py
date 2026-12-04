# -*- coding: utf-8 -*-
"""基础设施层：图数据库适配器（Neo4j），实现领域层的 GraphStore 端口。"""
from typing import Any, Dict, List, Optional

from neo4j import GraphDatabase

from ..config import NEO4J_CONFIG
from ..domain.port import GraphStore


class Neo4jGraph(GraphStore):
    """GraphStore 端口适配器：封装 Neo4j Driver，负责 query/write/explain/close。"""

    def __init__(self, config: Dict[str, Any] = None):
        cfg = config if config is not None else NEO4J_CONFIG
        self._database = cfg.get("database", "neo4j")
        self._driver = GraphDatabase.driver(cfg["uri"], auth=cfg["auth"])

    def query(self, cypher: str, params: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """执行 Cypher 查询（参数化），返回记录列表。"""
        with self._driver.session(database=self._database) as session:
            return session.run(cypher, params or {}).data()

    def write(self, cypher: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """执行写 Cypher（增删改，参数化），返回 summary counters。"""
        with self._driver.session(database=self._database) as session:
            result = session.run(cypher, params or {})
            counters = result.consume().counters
            return {
                "nodes_created": counters.nodes_created,
                "nodes_deleted": counters.nodes_deleted,
                "relationships_created": counters.relationships_created,
                "relationships_deleted": counters.relationships_deleted,
                "properties_set": counters.properties_set,
            }

    def explain(self, cypher: str) -> None:
        """用 EXPLAIN 让 Neo4j 校验语句合法性（只规划、不执行）。"""
        with self._driver.session(database=self._database) as session:
            session.run(f"EXPLAIN {cypher}")

    def close(self) -> None:
        if self._driver:
            self._driver.close()
