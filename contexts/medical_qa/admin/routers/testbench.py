# -*- coding: utf-8 -*-
"""管理后台：在线测试台接口。"""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import testbench
from ..deps import get_current_admin

router = APIRouter(prefix="/admin", tags=["admin-testbench"])


class TestRequest(BaseModel):
    question: str
    mode: str = "router"


@router.get("/testbench/modes")
def modes(_=Depends(get_current_admin)) -> Dict[str, Any]:
    return {"modes": list(testbench.VALID_MODES)}


@router.post("/testbench/run")
def run(req: TestRequest, _=Depends(get_current_admin)) -> Dict[str, Any]:
    if not req.question or not req.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")
    try:
        return testbench.run_test(req.question, req.mode)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
