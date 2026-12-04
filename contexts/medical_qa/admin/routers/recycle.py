# -*- coding: utf-8 -*-
"""管理后台：回收站接口。"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from .. import recycle_repo
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-recycle"])


@router.get("/recycle-bin")
def list_recycle_bin(
    item_type: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return recycle_repo.list_recycle_bin(item_type=item_type, page=page, page_size=page_size)


@router.post("/recycle-bin/{recycle_id}/restore")
def restore(recycle_id: int, _=Depends(get_current_admin)) -> Dict[str, Any]:
    try:
        if not recycle_repo.restore(recycle_id):
            raise HTTPException(status_code=404, detail="回收站记录不存在")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"ok": True}


@router.delete("/recycle-bin/{recycle_id}")
def purge(recycle_id: int, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not recycle_repo.purge(recycle_id):
        raise HTTPException(status_code=404, detail="回收站记录不存在")
    return {"ok": True}
