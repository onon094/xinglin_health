# -*- coding: utf-8 -*-
"""管理后台 SQLite 存储：每次操作用新连接 + 锁，保证 FastAPI 多线程下安全。"""
import sqlite3
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import ADMIN_DB_PATH, ADMIN_PASSWORD, ADMIN_USERNAME
from .security import hash_password

_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(ADMIN_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def execute(sql: str, params=(), fetch: bool = False) -> Any:
    """执行 SQL：fetch=True 返回 dict 列表，否则返回 lastrowid。"""
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute(sql, params)
            if fetch:
                return [dict(r) for r in cur.fetchall()]
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def init_db() -> None:
    """初始化表结构 + 首次创建管理员账号（初始密码从 .env 读）。"""
    with _lock:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS admin (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    time TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    detail TEXT
                );
                CREATE TABLE IF NOT EXISTS tokens (
                    token TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    answer TEXT,
                    mode TEXT,
                    intent TEXT,
                    ok INTEGER,
                    fallback INTEGER,
                    is_error INTEGER DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recycle_bin (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_type TEXT NOT NULL,
                    item_id INTEGER NOT NULL,
                    data TEXT,
                    deleted_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS unanswered_status (
                    conversation_id INTEGER PRIMARY KEY,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            cur = conn.execute("SELECT COUNT(*) AS c FROM admin")
            if cur.fetchone()["c"] == 0:
                if not ADMIN_PASSWORD:
                    raise RuntimeError("ADMIN_PASSWORD 未配置：请在 .env 中设置管理员初始密码")
                conn.execute(
                    "INSERT INTO admin (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (ADMIN_USERNAME, hash_password(ADMIN_PASSWORD), datetime.now().isoformat()),
                )
            conn.commit()
        finally:
            conn.close()
