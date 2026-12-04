# -*- coding: utf-8 -*-
"""未收录问题池：fallback=true 的拒答问答自动汇总，支持标记处理状态。"""
from datetime import datetime
from typing import Any, Dict, Optional

from .db import execute

VALID_STATUS = ("pending", "done", "ignored")


def list_unanswered(
    status: Optional[str] = None, page: int = 1, page_size: int = 20
) -> Dict[str, Any]:
    where = ["c.fallback = 1"]
    params: list = []
    if status:
        where.append("s.status = ?")
        params.append(status)
    where_sql = " AND ".join(where)

    total = execute(
        f"SELECT COUNT(*) AS c FROM conversations c "
        f"LEFT JOIN unanswered_status s ON c.id = s.conversation_id WHERE {where_sql}",
        params,
        fetch=True,
    )[0]["c"]
    offset = (page - 1) * page_size
    rows = execute(
        f"SELECT c.id, c.question, c.answer, c.intent, c.created_at, s.status AS status "
        f"FROM conversations c LEFT JOIN unanswered_status s ON c.id = s.conversation_id "
        f"WHERE {where_sql} ORDER BY c.id DESC LIMIT ? OFFSET ?",
        params + [page_size, offset],
        fetch=True,
    )
    for r in rows:
        r["status"] = r.get("status") or "pending"
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


def set_status(cid: int, status: str) -> bool:
    if status not in VALID_STATUS:
        raise ValueError(f"非法状态：{status}，允许：{'、'.join(VALID_STATUS)}")
    rows = execute(
        "SELECT id FROM conversations WHERE id = ? AND fallback = 1", (cid,), fetch=True
    )
    if not rows:
        return False
    now = datetime.now().isoformat()
    existing = execute(
        "SELECT conversation_id FROM unanswered_status WHERE conversation_id = ?", (cid,), fetch=True
    )
    if existing:
        execute(
            "UPDATE unanswered_status SET status = ?, updated_at = ? WHERE conversation_id = ?",
            (status, now, cid),
        )
    else:
        execute(
            "INSERT INTO unanswered_status (conversation_id, status, updated_at) VALUES (?, ?, ?)",
            (cid, status, now),
        )
    return True
