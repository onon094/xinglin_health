# -*- coding: utf-8 -*-
"""管理后台：登录 / 改密码 / 登录记录。"""
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from ...config import ADMIN_USERNAME
from ..db import execute
from ..deps import get_current_admin
from ..security import generate_token, hash_password, verify_password

router = APIRouter(prefix="/admin", tags=["admin-auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


def _record_login(username: str, success: bool, detail: str) -> None:
    execute(
        "INSERT INTO login_records (username, time, success, detail) VALUES (?, ?, ?, ?)",
        (username, datetime.now().isoformat(), 1 if success else 0, detail),
    )


@router.post("/login")
def login(req: LoginRequest) -> Dict[str, Any]:
    rows = execute(
        "SELECT password_hash FROM admin WHERE username = ?", (req.username,), fetch=True
    )
    if not rows or not verify_password(req.password, rows[0]["password_hash"]):
        _record_login(req.username, False, "用户名或密码错误")
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = generate_token()
    execute("INSERT INTO tokens (token, created_at) VALUES (?, ?)", (token, datetime.now().isoformat()))
    _record_login(req.username, True, "登录成功")
    return {"token": token, "username": req.username}


@router.post("/change-password")
def change_password(req: ChangePasswordRequest, _=Depends(get_current_admin)) -> Dict[str, Any]:
    rows = execute(
        "SELECT id, password_hash FROM admin WHERE username = ?", (ADMIN_USERNAME,), fetch=True
    )
    if not rows or not verify_password(req.old_password, rows[0]["password_hash"]):
        raise HTTPException(status_code=400, detail="旧密码错误")

    execute(
        "UPDATE admin SET password_hash = ? WHERE id = ?",
        (hash_password(req.new_password), rows[0]["id"]),
    )
    # 改密码后清空所有 token，强制重新登录
    execute("DELETE FROM tokens")
    return {"ok": True}


@router.get("/login-records")
def login_records(_=Depends(get_current_admin)) -> Dict[str, Any]:
    rows = execute(
        "SELECT time, username, success, detail FROM login_records ORDER BY id DESC LIMIT 100",
        fetch=True,
    )
    return {"records": rows}


@router.post("/logout")
def logout(_=Depends(get_current_admin), authorization: str = Header(None)) -> Dict[str, Any]:
    """登出：删除当前 token，使其立即失效。"""
    token = (authorization or "")[len("Bearer "):].strip()
    execute("DELETE FROM tokens WHERE token = ?", (token,))
    return {"ok": True}
