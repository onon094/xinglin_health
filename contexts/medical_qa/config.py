# -*- coding: utf-8 -*-
"""集中配置。

- 从项目根目录的 .env 读取密钥与连接参数（不写死敏感信息）。
- 所有文件路径基于项目根目录（本文件向上三级），不依赖 CWD，
  避免「必须在某个目录下运行」的脆弱性。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录：contexts/medical_qa/config.py -> xinglin/
ROOT = Path(__file__).resolve().parents[2]

# 显式加载根目录下的 .env
load_dotenv(ROOT / ".env")


def _env(key: str, default: str = "") -> str:
    """读取环境变量，空值回落到默认值。"""
    val = os.getenv(key)
    return val if val not in (None, "") else default


# ---- Neo4j ----
NEO4J_CONFIG = {
    "uri": _env("NEO4J_URI", "neo4j://127.0.0.1:7687"),
    "auth": (_env("NEO4J_USER", "neo4j"), _env("NEO4J_PASSWORD", "neo4j")),
    "database": _env("NEO4J_DATABASE", "neo4j"),
}

# ---- DeepSeek（NL2Cypher 与 RAG 生成共用，可分别扩展）----
DEEPSEEK_API_KEY = _env("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = _env("DEEPSEEK_MODEL", "deepseek-chat")

NL2CYPHER_LLM_CONFIG = {
    "model": DEEPSEEK_MODEL,
    "api_key": DEEPSEEK_API_KEY,
    "base_url": DEEPSEEK_BASE_URL,
}
RAG_LLM_CONFIG = {
    "model": DEEPSEEK_MODEL,
    "api_key": DEEPSEEK_API_KEY,
    "base_url": DEEPSEEK_BASE_URL,
}

# ---- 数据 / 资源路径（均基于项目根）----
MEDICAL_DATA_PATH = ROOT / "data" / "medical.json"       # 图谱源数据（建图用）
PDF_DATA_DIR = ROOT / "data" / "pdfs"                    # RAG 医学文献
EMBEDDING_MODEL = str(ROOT / "models" / "bge-m3")        # 向量化模型
MILVUS_CONFIG = {"uri": str(ROOT / "milvus_agent.db")}   # Milvus Lite 本地文件

# ---- 切片 / 检索参数 ----
CHUNK_SIZE = 600
CHUNK_OVERLAP = 100
RETRIEVAL_MODE = "dense"            # dense（单路）| hybrid（dense+sparse 加权融合）
HYBRID_WEIGHTS = [0.7, 0.3]
SEARCH_SCORE_THRESHOLD = 0.5        # 余弦相似度阈值，低于此值判为无关片段

# ---- 管理员后台 ----
ADMIN_USERNAME = _env("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = _env("ADMIN_PASSWORD", "")      # 初始密码，从 .env 读取（仅首次初始化用）
ADMIN_DB_PATH = str(ROOT / "admin.db")           # 管理后台 SQLite（会话/回收站/日志等）
