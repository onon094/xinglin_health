# -*- coding: utf-8 -*-
"""管理后台：知识图谱管理接口（节点/关系 CRUD）。"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import graph_repo
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-graph"])


class NodeCreate(BaseModel):
    label: str
    name: str
    props: Optional[Dict[str, Any]] = None


class NodeUpdate(BaseModel):
    name: Optional[str] = None
    props: Optional[Dict[str, Any]] = None


class RelCreate(BaseModel):
    start_id: str
    rel_type: str
    end_id: str
    props: Optional[Dict[str, Any]] = None


class RelUpdate(BaseModel):
    props: Optional[Dict[str, Any]] = None


def _guard(fn, **kwargs):
    """把白名单/校验类错误转成 400，明确报错不静默。"""
    try:
        return fn(**kwargs)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/graph/meta")
def meta(_=Depends(get_current_admin)) -> Dict[str, Any]:
    return graph_repo.get_meta()


@router.get("/graph/nodes")
def list_nodes(
    label: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return _guard(graph_repo.list_nodes, label=label, keyword=keyword, page=page, page_size=page_size)


@router.post("/graph/nodes")
def create_node(req: NodeCreate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    return _guard(graph_repo.create_node, label=req.label, name=req.name, props=req.props)


@router.put("/graph/nodes/{node_id}")
def update_node(node_id: str, req: NodeUpdate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    return _guard(graph_repo.update_node, node_id=node_id, name=req.name, props=req.props)


@router.delete("/graph/nodes/{node_id}")
def delete_node(node_id: str, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not graph_repo.delete_node(node_id):
        raise HTTPException(status_code=404, detail="节点不存在")
    return {"ok": True}


@router.get("/graph/relationships")
def list_relationships(
    rel_type: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return _guard(
        graph_repo.list_relationships, rel_type=rel_type, keyword=keyword, page=page, page_size=page_size
    )


@router.post("/graph/relationships")
def create_relationship(req: RelCreate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    return _guard(
        graph_repo.create_relationship,
        start_id=req.start_id, rel_type=req.rel_type, end_id=req.end_id, props=req.props,
    )


@router.put("/graph/relationships/{rel_id}")
def update_relationship(rel_id: str, req: RelUpdate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    return _guard(graph_repo.update_relationship, rel_id=rel_id, props=req.props)


@router.delete("/graph/relationships/{rel_id}")
def delete_relationship(rel_id: str, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not graph_repo.delete_relationship(rel_id):
        raise HTTPException(status_code=404, detail="关系不存在")
    return {"ok": True}
