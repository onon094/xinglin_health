# -*- coding: utf-8 -*-
"""回收站：会话/图谱节点/图谱关系/向量条目 的列表、恢复、彻底删除。

- 图谱节点恢复时，连带关系一并恢复（两端都在才恢复，不产生孤儿关系）；
- 回收站记录保留 30 天，查看时自动清理超期记录。
"""
import json
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from ..domain.graph.schemas import MEDICAL_GRAPH_SCHEMA
from ..infrastructure.graph import Neo4jGraph
from ..infrastructure.vectorstore import get_shared_store
from .db import execute

RETENTION_DAYS = 30
NODE_LABELS = set(MEDICAL_GRAPH_SCHEMA["nodes"].keys())
REL_TYPES = set(MEDICAL_GRAPH_SCHEMA["relationships"].keys())


def _summarize(item_type: str, d: Dict[str, Any]) -> str:
    if item_type == "conversation":
        return d.get("question", "")[:50]
    if item_type == "vector_item":
        return d.get("text", "")[:50]
    if item_type == "graph_node":
        return f"节点：{d['node']['props'].get('name', '')}（连带关系 {len(d.get('relationships', []))} 条）"
    if item_type == "graph_relationship":
        return f"{d.get('start_name', '')} -[{d.get('type', '')}]-> {d.get('end_name', '')}"
    return ""


def list_recycle_bin(
    item_type: Optional[str] = None, page: int = 1, page_size: int = 20
) -> Dict[str, Any]:
    # 自动清理超期记录（30 天）
    cutoff = (datetime.now() - timedelta(days=RETENTION_DAYS)).isoformat()
    execute("DELETE FROM recycle_bin WHERE deleted_at < ?", (cutoff,))

    where: list = []
    params: list = []
    if item_type:
        where.append("item_type = ?")
        params.append(item_type)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = execute(f"SELECT COUNT(*) AS c FROM recycle_bin {where_sql}", params, fetch=True)[0]["c"]
    offset = (page - 1) * page_size
    rows = execute(
        f"SELECT id, item_type, item_id, deleted_at, data FROM recycle_bin {where_sql} "
        f"ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [page_size, offset],
        fetch=True,
    )
    for r in rows:
        try:
            r["summary"] = _summarize(r["item_type"], json.loads(r["data"]))
        except Exception:  # noqa: BLE001
            r["summary"] = "(数据解析失败)"
        r.pop("data", None)
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "retention_days": RETENTION_DAYS,
    }


def restore(recycle_id: int) -> bool:
    rows = execute("SELECT * FROM recycle_bin WHERE id = ?", (recycle_id,), fetch=True)
    if not rows:
        return False
    r = rows[0]
    data = json.loads(r["data"])
    _do_restore(r["item_type"], data)
    execute("DELETE FROM recycle_bin WHERE id = ?", (recycle_id,))
    return True


def purge(recycle_id: int) -> bool:
    rows = execute("SELECT id FROM recycle_bin WHERE id = ?", (recycle_id,), fetch=True)
    if not rows:
        return False
    execute("DELETE FROM recycle_bin WHERE id = ?", (recycle_id,))
    return True


def _do_restore(item_type: str, data: Dict[str, Any]) -> None:
    if item_type == "conversation":
        execute(
            "INSERT INTO conversations (question, answer, mode, intent, ok, fallback, is_error, error, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                data.get("question"), data.get("answer"), data.get("mode"), data.get("intent"),
                data.get("ok"), data.get("fallback"), data.get("is_error"), data.get("error"),
                data.get("created_at"),
            ),
        )
    elif item_type == "vector_item":
        get_shared_store().add_text(data["text"], data["source"], data.get("page", 0))
    elif item_type == "graph_relationship":
        _restore_relationship(data)
    elif item_type == "graph_node":
        _restore_node(data)
    else:
        raise ValueError(f"未知回收站类型：{item_type}")


def _restore_relationship(data: Dict[str, Any]) -> None:
    rel_type = data["type"]
    start_label = data["start_label"]
    end_label = data["end_label"]
    if rel_type not in REL_TYPES or start_label not in NODE_LABELS or end_label not in NODE_LABELS:
        raise ValueError("回收站数据含非法标签/关系类型")

    g = Neo4jGraph()
    try:
        start = g.query(
            f"MATCH (a:{start_label}) WHERE a.name = $n RETURN elementId(a) AS id", {"n": data["start_name"]}
        )
        if not start:
            raise ValueError(f"起点节点不存在：{start_label}:{data['start_name']}")
        end = g.query(
            f"MATCH (b:{end_label}) WHERE b.name = $n RETURN elementId(b) AS id", {"n": data["end_name"]}
        )
        if not end:
            raise ValueError(f"终点节点不存在：{end_label}:{data['end_name']}")
        _create_rel(g, data)
    finally:
        g.close()


def _restore_node(data: Dict[str, Any]) -> None:
    node = data["node"]
    label = node["label"]
    if label not in NODE_LABELS:
        raise ValueError(f"非法节点标签：{label}")
    name = node["props"].get("name", "")

    g = Neo4jGraph()
    try:
        dup = g.query(f"MATCH (n:{label}) WHERE n.name = $n RETURN count(n) AS c", {"n": name})
        if dup[0]["c"] > 0:
            raise ValueError(f"标签 {label} 下已存在同名节点：{name}")
        g.write(f"CREATE (n:{label}) SET n = $props", {"props": node["props"]})
        # 连带关系一并恢复（两端都在才恢复，某端不在则跳过，不产生孤儿关系）
        for rel in data.get("relationships", []):
            try:
                _create_rel(g, rel)
            except Exception:  # noqa: BLE001
                pass
    finally:
        g.close()


def _create_rel(g: Neo4jGraph, rel: Dict[str, Any]) -> None:
    rel_type = rel["type"]
    start_label = rel["start_label"]
    end_label = rel["end_label"]
    if rel_type not in REL_TYPES or start_label not in NODE_LABELS or end_label not in NODE_LABELS:
        return
    props = rel.get("props") or {}
    set_sql = " SET r = $props" if props else ""
    params: Dict[str, Any] = {"sn": rel["start_name"], "en": rel["end_name"]}
    if props:
        params["props"] = props
    g.write(
        f"MATCH (a:{start_label}) WHERE a.name = $sn MATCH (b:{end_label}) WHERE b.name = $en "
        f"CREATE (a)-[r:{rel_type}]->(b){set_sql}",
        params,
    )
