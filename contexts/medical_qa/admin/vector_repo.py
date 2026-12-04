# -*- coding: utf-8 -*-
"""向量库管理数据访问：条目增删改查 + 自动重新向量化 + 回收站打包。"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..infrastructure.vectorstore import get_shared_store
from .db import execute


def _store():
    return get_shared_store()


def list_items(
    source: Optional[str] = None,
    keyword: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    return _store().list_items(source=source, keyword=keyword, page=page, page_size=page_size)


def list_sources() -> List[str]:
    return _store().list_sources()


def add_text(text: str, source: str, page: int = 0) -> Dict[str, Any]:
    return _store().add_text(text=text, source=source, page=page)


def update_text(doc_id: str, text: str) -> Dict[str, Any]:
    return _store().update_text(doc_id=doc_id, text=text)


def delete_text(doc_id: str) -> bool:
    data = _store().delete_text(doc_id)
    if data is None:
        return False
    execute(
        "INSERT INTO recycle_bin (item_type, item_id, data, deleted_at) VALUES (?, ?, ?, ?)",
        ("vector_item", doc_id, json.dumps(data, ensure_ascii=False), datetime.now().isoformat()),
    )
    return True


def rebuild() -> Dict[str, Any]:
    return _store().rebuild()
