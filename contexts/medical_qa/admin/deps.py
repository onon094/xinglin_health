# -*- coding: utf-8 -*-
"""FastAPI 依赖：管理员鉴权（未登录/无效/过期 token 一律 401）。"""
from datetime import datetime, timedelta

from fastapi import Header, HTTPException

from .db import execute

TOKEN_TTL_SECONDS = 24 * 3600  # token 有效期 24 小时


def get_current_admin(authorization: str = Header(None)) -> str:
    """校验 Authorization: Bearer <token>，返回 token。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    token = authorization[len("Bearer "):].strip()
    rows = execute("SELECT created_at FROM tokens WHERE token = ?", (token,), fetch=True)
    if not rows:
        raise HTTPException(status_code=401, detail="token 无效或已失效")

    # TTL 过期校验
    try:
        created = datetime.fromisoformat(rows[0]["created_at"])
    except ValueError:
        raise HTTPException(status_code=401, detail="token 无效") from None
    if datetime.now() - created > timedelta(seconds=TOKEN_TTL_SECONDS):
        execute("DELETE FROM tokens WHERE token = ?", (token,))
        raise HTTPException(status_code=401, detail="token 已过期，请重新登录")
    return token
