# -*- coding: utf-8 -*-
"""管理后台：总览页。"""
from datetime import date
from typing import Any, Dict

from fastapi import APIRouter, Depends

from ..db import execute
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-dashboard"])


def _graph_stats() -> Dict[str, Any]:
    from ...infrastructure.graph import Neo4jGraph

    g = Neo4jGraph()
    try:
        node_rows = g.query("MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt ORDER BY cnt DESC")
        rel_rows = g.query("MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt ORDER BY cnt DESC")
    finally:
        g.close()
    nodes = {r["label"]: r["cnt"] for r in node_rows}
    rels = {r["type"]: r["cnt"] for r in rel_rows}
    return {
        "nodes": nodes,
        "total_nodes": sum(nodes.values()),
        "relationships": rels,
        "total_relationships": sum(rels.values()),
    }


def _vector_count() -> int:
    try:
        from ...infrastructure.vectorstore import get_shared_store

        return get_shared_store().count()
    except Exception:  # noqa: BLE001
        return -1


def _conversation_stats() -> Dict[str, Any]:
    today = date.today().isoformat()
    total = execute(
        "SELECT COUNT(*) AS c FROM conversations WHERE created_at >= ?", (today,), fetch=True
    )[0]["c"]
    fallback = execute(
        "SELECT COUNT(*) AS c FROM conversations WHERE created_at >= ? AND fallback = 1",
        (today,),
        fetch=True,
    )[0]["c"]
    return {
        "today": total,
        "fallback": fallback,
        "fallback_rate": round(fallback / total, 4) if total else 0.0,
    }


def _check_neo4j() -> bool:
    try:
        from ...infrastructure.graph import Neo4jGraph

        g = Neo4jGraph()
        g.query("MATCH (n) RETURN count(n) AS c LIMIT 1")
        g.close()
        return True
    except Exception:  # noqa: BLE001
        return False


def _check_milvus() -> bool:
    try:
        from ...infrastructure.vectorstore import get_shared_store

        return get_shared_store().count() >= 0
    except Exception:  # noqa: BLE001
        return False


def _check_llm() -> bool:
    try:
        from ...infrastructure.llm import OpenAILlm

        llm = OpenAILlm()
        resp = llm.complete("你是助手", "只回复 ok", temperature=0.0, max_tokens=4)
        return bool(resp and resp.strip())
    except Exception:  # noqa: BLE001
        return False


# 探活结果短时缓存（避免每次刷新总览页都打一次 LLM + 全库统计）
_health_cache: Dict[str, Any] = {"time": 0.0, "data": None}
HEALTH_TTL_SECONDS = 30


def _cached_health() -> Dict[str, Any]:
    import time

    now = time.time()
    if _health_cache["data"] is not None and now - _health_cache["time"] < HEALTH_TTL_SECONDS:
        return _health_cache["data"]
    data = {
        "neo4j": _check_neo4j(),
        "milvus": _check_milvus(),
        "llm": _check_llm(),
    }
    _health_cache["time"] = now
    _health_cache["data"] = data
    return data


@router.get("/dashboard")
def dashboard(_=Depends(get_current_admin)) -> Dict[str, Any]:
    return {
        "graph": _graph_stats(),
        "vector": {"count": _vector_count()},
        "conversations": _conversation_stats(),
        "health": _cached_health(),
    }
