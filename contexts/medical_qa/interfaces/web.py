# -*- coding: utf-8 -*-
"""接口层：FastAPI Web 服务（前后端分离的后端 API）。

端点：
- GET  /health   服务健康检查
- POST /v1/chat  问答接口（统一入口，后端内部走意图路由）

前端只传 question，不感知路径选择：后端 IntentRouter 先做意图分析，
再自动路由到三条子路径（图谱 / 文献 / 双路）之一。
异常不再吞掉：出错时在响应里返回 error 字段，方便定位病根。
"""
from typing import Any, Dict, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..admin.conversations import record_conversation
from ..admin.db import init_db
from ..admin.routers.auth import router as auth_router
from ..admin.routers.conversations import router as conversations_router
from ..admin.routers.dashboard import router as dashboard_router
from ..admin.routers.graph import router as graph_router
from ..admin.routers.recycle import router as recycle_router
from ..admin.routers.testbench import router as testbench_router
from ..admin.routers.unanswered import router as unanswered_router
from ..admin.routers.vector import router as vector_router
from ..config import ROOT

app = FastAPI(title="杏林大健康 AI 问答系统", version="1.0.0")

# 前后端分离：允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 管理后台路由（/admin 前缀）
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(conversations_router)
app.include_router(graph_router)
app.include_router(vector_router)
app.include_router(unanswered_router)
app.include_router(testbench_router)
app.include_router(recycle_router)

# 管理后台静态页面（前后端分离：前端走 /admin-ui 访问）
app.mount("/admin-ui", StaticFiles(directory=str(ROOT / "admin_static"), html=True), name="admin-ui")

# 初始化管理后台数据库（首次创建管理员账号）
init_db()

# 意图路由单例（懒加载，初始化较重）
_router: Optional[Any] = None


def get_router():
    global _router
    if _router is None:
        from ..application.intent_router import IntentRouter

        _router = IntentRouter()
    return _router


class ChatRequest(BaseModel):
    question: str


@app.get("/health")
def health() -> Dict[str, Any]:
    """服务健康检查：返回服务与依赖状态。"""
    neo4j_ok = True
    try:
        from ..infrastructure.graph import Neo4jGraph

        g = Neo4jGraph()
        g.query("MATCH (n) RETURN count(n) AS c LIMIT 1")
        g.close()
    except Exception:  # noqa: BLE001
        neo4j_ok = False

    return {
        "status": "ok" if neo4j_ok else "degraded",
        "neo4j": "connected" if neo4j_ok else "unavailable",
    }


@app.post("/v1/chat")
def chat(req: ChatRequest) -> Dict[str, Any]:
    """问答接口：返回 answer / ok / fallback / source / intent，出错时返回 error。"""
    question = (req.question or "").strip()
    if not question:
        return {
            "answer": "请输入您想咨询的问题。",
            "ok": True,
            "fallback": True,
            "source": [],
            "intent": "",
        }

    try:
        router = get_router()
        result = router.chat(question)
        # 成功（含拒答）也落库，保留 ok/fallback 原始值；db_intent 区分一次命中与兜底命中
        record_conversation(
            question=question,
            answer=result.get("answer", ""),
            mode="router",
            intent=result.get("db_intent", result.get("intent", "")),
            ok=result.get("ok", True),
            fallback=result.get("fallback", False),
            is_error=False,
        )
        return {
            "answer": result.get("answer", ""),
            "ok": result.get("ok", True),
            "fallback": result.get("fallback", False),
            "source": result.get("source", []),
            "intent": result.get("intent", ""),
        }
    except Exception as e:  # noqa: BLE001 —— 详细错误落库+日志，对外不暴露内部实现
        detail = f"{type(e).__name__}: {e}"
        record_conversation(
            question=question,
            answer="",
            mode="router",
            intent="",
            ok=False,
            fallback=False,
            is_error=True,
            error=detail,
        )
        print(f"[问答异常] {detail}")  # 服务端日志
        return {
            "answer": "抱歉，系统暂时无法处理该问题，请稍后重试。",
            "ok": False,
            "fallback": False,
            "source": [],
            "intent": "",
        }


# 共享静态资源（公共 CSS 等），两端统一引用 /static/common.css
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

# 用户端静态页（挂在根路径）。注意：必须最后注册，避免吞掉前面的 /health、/v1/chat、/admin、/admin-ui 路由
app.mount("/", StaticFiles(directory=str(ROOT / "web_static"), html=True), name="web")
