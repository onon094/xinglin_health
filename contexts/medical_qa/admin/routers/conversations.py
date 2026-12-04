# -*- coding: utf-8 -*-
"""管理后台：会话管理接口。"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from .. import conversations as repo
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-conversations"])


def _parse_fallback(fallback: Optional[str]) -> Optional[bool]:
    if fallback is None:
        return None
    return fallback.lower() in ("true", "1", "yes")


@router.get("/conversations")
def list_conversations(
    keyword: Optional[str] = None,
    mode: Optional[str] = None,
    fallback: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    _=Depends(get_current_admin),
) -> Dict[str, Any]:
    return repo.list_conversations(
        keyword=keyword, mode=mode, fallback=_parse_fallback(fallback),
        start=start, end=end, page=page, page_size=page_size,
    )


@router.get("/conversations/export")
def export_conversations(
    keyword: Optional[str] = None,
    mode: Optional[str] = None,
    fallback: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    _=Depends(get_current_admin),
):
    csv = repo.export_conversations(
        keyword=keyword, mode=mode, fallback=_parse_fallback(fallback), start=start, end=end
    )
    return PlainTextResponse(
        csv,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=conversations.csv"},
    )


@router.get("/conversations/{cid}")
def get_conversation(cid: int, _=Depends(get_current_admin)) -> Dict[str, Any]:
    conv = repo.get_conversation(cid)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conv


@router.delete("/conversations/{cid}")
def delete_conversation(cid: int, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not repo.delete_conversation(cid):
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"ok": True}
