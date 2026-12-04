# -*- coding: utf-8 -*-
"""管理后台：向量库数据管理接口。"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import vector_repo
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-vector"])


class VectorCreate(BaseModel):
    text: str
    source: str
    page: Optional[int] = 0


class VectorUpdate(BaseModel):
    text: str


@router.get("/vector/sources")
def sources(_=Depends(get_current_admin)) -> Dict[str, Any]:
    return {"sources": vector_repo.list_sources()}


@router.get("/vector/items")
def list_items(
    source: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return vector_repo.list_items(source=source, keyword=keyword, page=page, page_size=page_size)


@router.post("/vector/items")
def add_text(req: VectorCreate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    try:
        return vector_repo.add_text(text=req.text, source=req.source, page=req.page)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.put("/vector/items/{doc_id}")
def update_text(doc_id: str, req: VectorUpdate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    try:
        return vector_repo.update_text(doc_id=doc_id, text=req.text)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.delete("/vector/items/{doc_id}")
def delete_text(doc_id: str, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not vector_repo.delete_text(doc_id):
        raise HTTPException(status_code=404, detail="条目不存在")
    return {"ok": True}


@router.post("/vector/rebuild")
def rebuild(_=Depends(get_current_admin)) -> Dict[str, Any]:
    try:
        return vector_repo.rebuild()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
