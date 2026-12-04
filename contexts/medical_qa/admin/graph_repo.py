# -*- coding: utf-8 -*-
"""图谱管理数据访问：节点/关系 CRUD。

安全规则：
- 标签、关系类型、节点属性名全部走 schema 白名单校验；
- 标签/关系类型/属性名经白名单校验后才拼进 Cypher（Cypher 语法本身无法参数化这些标识符），
  其余值（name、属性值、elementId）一律参数化；
- 节点删除进回收站时，把连带关系一并打包（用 name+label 记录，供模块8按 name 重建恢复）。
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..domain.graph.schemas import MEDICAL_GRAPH_SCHEMA
from ..infrastructure.graph import Neo4jGraph
from .db import execute

NODE_LABELS: List[str] = list(MEDICAL_GRAPH_SCHEMA["nodes"].keys())
REL_TYPES: List[str] = list(MEDICAL_GRAPH_SCHEMA["relationships"].keys())
REL_SCHEMA: Dict[str, Any] = MEDICAL_GRAPH_SCHEMA["relationships"]
# 每个标签允许的属性名（name + schema 定义的属性）
NODE_ALLOWED_PROPS: Dict[str, List[str]] = {
    label: ["name"] + list(info["properties"].keys())
    for label, info in MEDICAL_GRAPH_SCHEMA["nodes"].items()
}


def get_meta() -> Dict[str, Any]:
    """返回标签/关系类型/属性定义，供前端动态构建表单。"""
    return {
        "node_labels": NODE_LABELS,
        "rel_types": REL_TYPES,
        "nodes": MEDICAL_GRAPH_SCHEMA["nodes"],
        "relationships": REL_SCHEMA,
    }


def _validate_label(label: str) -> None:
    if label not in NODE_LABELS:
        raise ValueError(f"非法节点标签：{label}，允许：{'、'.join(NODE_LABELS)}")


def _validate_rel_type(rel_type: str) -> None:
    if rel_type not in REL_TYPES:
        raise ValueError(f"非法关系类型：{rel_type}，允许：{'、'.join(REL_TYPES)}")


def _validate_node_props(label: str, props: Dict[str, Any]) -> None:
    allowed = NODE_ALLOWED_PROPS[label]
    for key in props:
        if key not in allowed:
            raise ValueError(f"标签 {label} 不允许属性：{key}，允许：{'、'.join(allowed)}")


def _g() -> Neo4jGraph:
    return Neo4jGraph()


# ---------------- 节点 ----------------

def list_nodes(
    label: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    if label:
        _validate_label(label)
    match = f"MATCH (n:{label})" if label else "MATCH (n)"
    where: List[str] = []
    params: Dict[str, Any] = {}
    if keyword:
        where.append("n.name CONTAINS $keyword")
        params["keyword"] = keyword
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    g = _g()
    try:
        total = g.query(match + where_sql + " RETURN count(n) AS c", params)[0]["c"]
        skip = (page - 1) * page_size
        rows = g.query(
            match + where_sql
            + " RETURN elementId(n) AS id, labels(n) AS labels, n.name AS name, properties(n) AS props"
            + " ORDER BY n.name SKIP $skip LIMIT $limit",
            {**params, "skip": skip, "limit": page_size},
        )
    finally:
        g.close()
    for r in rows:
        r["label"] = r["labels"][0] if r.get("labels") else ""
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


def get_node(node_id: str) -> Optional[Dict[str, Any]]:
    g = _g()
    try:
        rows = g.query(
            "MATCH (n) WHERE elementId(n) = $id RETURN elementId(n) AS id, labels(n) AS labels, n.name AS name, properties(n) AS props",
            {"id": node_id},
        )
    finally:
        g.close()
    if not rows:
        return None
    r = rows[0]
    r["label"] = r["labels"][0] if r.get("labels") else ""
    return r


def create_node(label: str, name: str, props: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    _validate_label(label)
    name = (name or "").strip()
    if not name:
        raise ValueError("节点名称不能为空")
    props = props or {}
    _validate_node_props(label, props)

    g = _g()
    try:
        dup = g.query(f"MATCH (n:{label}) WHERE n.name = $name RETURN count(n) AS c", {"name": name})
        if dup[0]["c"] > 0:
            raise ValueError(f"标签 {label} 下已存在同名节点：{name}")

        set_parts = ["n.name = $name"]
        params: Dict[str, Any] = {"name": name}
        for k, v in props.items():
            set_parts.append(f"n.{k} = $p_{k}")
            params[f"p_{k}"] = v
        g.write(f"CREATE (n:{label}) SET {', '.join(set_parts)}", params)
    finally:
        g.close()
    return {"ok": True}


def update_node(
    node_id: str, name: Optional[str] = None, props: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    g = _g()
    try:
        row = g.query(
            "MATCH (n) WHERE elementId(n) = $id RETURN labels(n) AS labels", {"id": node_id}
        )
        if not row:
            raise ValueError("节点不存在")
        label = row[0]["labels"][0]

        set_parts: List[str] = []
        params: Dict[str, Any] = {"id": node_id}
        if name is not None:
            set_parts.append("n.name = $name")
            params["name"] = name
        if props:
            _validate_node_props(label, props)
            for k, v in props.items():
                set_parts.append(f"n.{k} = $p_{k}")
                params[f"p_{k}"] = v
        if set_parts:
            g.write("MATCH (n) WHERE elementId(n) = $id SET " + ", ".join(set_parts), params)
    finally:
        g.close()
    return {"ok": True}


def delete_node(node_id: str) -> bool:
    g = _g()
    try:
        node = g.query(
            "MATCH (n) WHERE elementId(n) = $id RETURN labels(n) AS labels, properties(n) AS props",
            {"id": node_id},
        )
        if not node:
            return False
        rels = g.query(
            "MATCH (n)-[r]-() WHERE elementId(n) = $id "
            "RETURN elementId(r) AS rel_id, type(r) AS type, properties(r) AS props, "
            "labels(startNode(r)) AS start_labels, startNode(r).name AS start_name, "
            "labels(endNode(r)) AS end_labels, endNode(r).name AS end_name",
            {"id": node_id},
        )
        # 自环关系在无向匹配中会重复出现，按 elementId 去重；
        # startNode/endNode 保证打包的方向是关系真实方向（修复旧的无向 a/b 方向丢失问题）
        seen: Dict[str, Any] = {}
        for r in rels:
            seen.setdefault(r["rel_id"], r)
        rels = list(seen.values())
        data = {
            "node": {
                "label": node[0]["labels"][0],
                "props": node[0]["props"],
            },
            "relationships": [
                {
                    "type": r["type"],
                    "start_label": r["start_labels"][0],
                    "start_name": r["start_name"],
                    "end_label": r["end_labels"][0],
                    "end_name": r["end_name"],
                    "props": r["props"],
                }
                for r in rels
            ],
        }
        execute(
            "INSERT INTO recycle_bin (item_type, item_id, data, deleted_at) VALUES (?, ?, ?, ?)",
            ("graph_node", node_id, json.dumps(data, ensure_ascii=False), datetime.now().isoformat()),
        )
        g.write("MATCH (n) WHERE elementId(n) = $id DETACH DELETE n", {"id": node_id})
    finally:
        g.close()
    return True


# ---------------- 关系 ----------------

def list_relationships(
    rel_type: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    if rel_type:
        _validate_rel_type(rel_type)
    match = f"MATCH (a)-[r:{rel_type}]->(b)" if rel_type else "MATCH (a)-[r]->(b)"
    where: List[str] = []
    params: Dict[str, Any] = {}
    if keyword:
        where.append("(a.name CONTAINS $keyword OR b.name CONTAINS $keyword)")
        params["keyword"] = keyword
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    g = _g()
    try:
        total = g.query(match + where_sql + " RETURN count(r) AS c", params)[0]["c"]
        skip = (page - 1) * page_size
        rows = g.query(
            match + where_sql
            + " RETURN elementId(r) AS id, type(r) AS type, properties(r) AS props, "
            + "elementId(a) AS start_id, labels(a) AS start_labels, a.name AS start_name, "
            + "elementId(b) AS end_id, labels(b) AS end_labels, b.name AS end_name"
            + " ORDER BY a.name SKIP $skip LIMIT $limit",
            {**params, "skip": skip, "limit": page_size},
        )
    finally:
        g.close()
    for r in rows:
        r["start_label"] = r["start_labels"][0] if r.get("start_labels") else ""
        r["end_label"] = r["end_labels"][0] if r.get("end_labels") else ""
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


def create_relationship(
    start_id: str, rel_type: str, end_id: str, props: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    _validate_rel_type(rel_type)
    props = props or {}
    g = _g()
    try:
        start = g.query(
            "MATCH (a) WHERE elementId(a) = $id RETURN a.name AS name", {"id": start_id}
        )
        if not start:
            raise ValueError("起点节点不存在")
        end = g.query(
            "MATCH (b) WHERE elementId(b) = $id RETURN b.name AS name", {"id": end_id}
        )
        if not end:
            raise ValueError("终点节点不存在")

        set_sql = " SET r = $props" if props else ""
        params: Dict[str, Any] = {"sid": start_id, "eid": end_id}
        if props:
            params["props"] = props
        g.write(
            f"MATCH (a) WHERE elementId(a) = $sid MATCH (b) WHERE elementId(b) = $eid "
            f"CREATE (a)-[r:{rel_type}]->(b){set_sql}",
            params,
        )
    finally:
        g.close()
    return {"ok": True}


def update_relationship(rel_id: str, props: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    props = props or {}
    if not props:
        return {"ok": True}
    g = _g()
    try:
        row = g.query(
            "MATCH ()-[r]->() WHERE elementId(r) = $id RETURN elementId(r) AS id", {"id": rel_id}
        )
        if not row:
            raise ValueError("关系不存在")
        # SET r += $props 合并更新，不覆盖已有属性（如 evidence 之外的历史属性）
        g.write("MATCH ()-[r]->() WHERE elementId(r) = $id SET r += $props", {"id": rel_id, "props": props})
    finally:
        g.close()
    return {"ok": True}


def delete_relationship(rel_id: str) -> bool:
    g = _g()
    try:
        row = g.query(
            "MATCH (a)-[r]->(b) WHERE elementId(r) = $id "
            "RETURN type(r) AS type, properties(r) AS props, "
            "labels(a) AS start_labels, a.name AS start_name, labels(b) AS end_labels, b.name AS end_name",
            {"id": rel_id},
        )
        if not row:
            return False
        r = row[0]
        data = {
            "type": r["type"],
            "start_label": r["start_labels"][0],
            "start_name": r["start_name"],
            "end_label": r["end_labels"][0],
            "end_name": r["end_name"],
            "props": r["props"],
        }
        execute(
            "INSERT INTO recycle_bin (item_type, item_id, data, deleted_at) VALUES (?, ?, ?, ?)",
            ("graph_relationship", rel_id, json.dumps(data, ensure_ascii=False), datetime.now().isoformat()),
        )
        g.write("MATCH ()-[r]->() WHERE elementId(r) = $id DELETE r", {"id": rel_id})
    finally:
        g.close()
    return True
