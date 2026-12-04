# -*- coding: utf-8 -*-
"""会话存储：落库 / 查询 / 删除（进回收站）/ 导出。"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from .db import execute


def record_conversation(
    question: str,
    answer: str = "",
    mode: str = "",
    intent: str = "",
    ok: Optional[bool] = None,
    fallback: Optional[bool] = None,
    is_error: bool = False,
    error: Optional[str] = None,
) -> int:
    """落库一条会话（成功或报错都记，报错时 is_error=1 并记 error）。"""
    return execute(
        "INSERT INTO conversations (question, answer, mode, intent, ok, fallback, is_error, error, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            question,
            answer,
            mode,
            intent,
            1 if ok else 0,
            1 if fallback else 0,
            1 if is_error else 0,
            error,
            datetime.now().isoformat(),
        ),
    )


def list_conversations(
    keyword: Optional[str] = None,
    mode: Optional[str] = None,
    fallback: Optional[bool] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    """筛选 + 分页。fallback=None 表示不过滤；ok/fallback 原始值一并返回。"""
    where: List[str] = []
    params: List[Any] = []
    if keyword:
        where.append("(question LIKE ? OR answer LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw])
    if mode:
        where.append("mode = ?")
        params.append(mode)
    if fallback is not None:
        where.append("fallback = ?")
        params.append(1 if fallback else 0)
    if start:
        where.append("created_at >= ?")
        params.append(start)
    if end:
        where.append("created_at <= ?")
        params.append(end)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = execute(f"SELECT COUNT(*) AS c FROM conversations {where_sql}", params, fetch=True)[0]["c"]
    offset = (page - 1) * page_size
    rows = execute(
        f"SELECT * FROM conversations {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [page_size, offset],
        fetch=True,
    )
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


def get_conversation(cid: int) -> Optional[Dict[str, Any]]:
    rows = execute("SELECT * FROM conversations WHERE id = ?", (cid,), fetch=True)
    return rows[0] if rows else None


def delete_conversation(cid: int) -> bool:
    """删除会话进回收站（打包完整数据，供恢复）。"""
    conv = get_conversation(cid)
    if not conv:
        return False
    execute(
        "INSERT INTO recycle_bin (item_type, item_id, data, deleted_at) VALUES (?, ?, ?, ?)",
        ("conversation", cid, json.dumps(conv, ensure_ascii=False), datetime.now().isoformat()),
    )
    execute("DELETE FROM conversations WHERE id = ?", (cid,))
    return True


def export_conversations(**filters) -> str:
    """导出为 CSV 文本（不设上限，导出全部匹配项）。"""
    result = list_conversations(page=1, page_size=100000, **filters)
    header = "id,question,answer,mode,intent,ok,fallback,is_error,error,created_at"
    lines = [header]

    def esc(v):
        if v is None:
            return ""
        return '"' + str(v).replace('"', '""').replace("\n", " ") + '"'

    for r in result["items"]:
        lines.append(
            ",".join(
                [
                    esc(r["id"]), esc(r["question"]), esc(r["answer"]), esc(r["mode"]),
                    esc(r["intent"]), str(r["ok"]), str(r["fallback"]), str(r["is_error"]),
                    esc(r["error"]), esc(r["created_at"]),
                ]
            )
        )
    return "\n".join(lines)
