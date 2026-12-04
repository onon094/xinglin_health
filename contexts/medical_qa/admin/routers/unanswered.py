# -*- coding: utf-8 -*-
"""管理后台：未收录问题池接口。"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import unanswered_repo
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-unanswered"])


class StatusUpdate(BaseModel):
    status: str  # pending / done / ignored


@router.get("/unanswered")
def list_unanswered(
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return unanswered_repo.list_unanswered(status=status, page=page, page_size=page_size)


@router.post("/unanswered/{cid}/status")
def set_status(cid: int, req: StatusUpdate, _=Depends(get_current_admin)) -> Dict[str, Any]:
    try:
        if not unanswered_repo.set_status(cid, req.status):
            raise HTTPException(status_code=404, detail="拒答会话不存在")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"ok": True}
