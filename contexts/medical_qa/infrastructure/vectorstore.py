# -*- coding: utf-8 -*-
"""向量库操作：Milvus Lite（dense 稠密 + sparse BM25 双字段）。

- prepare_documents：读取 PDF 医学文献 -> 切片 -> 转成带 doc_id/source/page 的 Document。
- MilvusVectorStore.create：首批建 schema（dense + sparse 双字段），其余分批写入。
- MilvusVectorStore.search：默认 dense 单路（IP 内积 = 余弦相似度），按阈值过滤无关结果；
  设 RETRIEVAL_MODE=hybrid 可切 dense+sparse 双路加权融合。

用法：python -m contexts.medical_qa.infrastructure.vectorstore  # 一次性构建索引
"""
import os
import uuid
from typing import Dict, List, Optional, Tuple

from langchain_core.documents import Document
from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from ..config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    HYBRID_WEIGHTS,
    MILVUS_CONFIG,
    PDF_DATA_DIR,
    RETRIEVAL_MODE,
    SEARCH_SCORE_THRESHOLD,
)
from .embeddings import create_embeddings

COLLECTION_NAME = "medical_literature"

# metric_type: IP 内积（embedding 已归一化，等价余弦相似度）；FLAT 精确检索
DENSE_INDEX = {"metric_type": "IP", "index_type": "FLAT"}
# 稀疏向量：BM25 关键词匹配打分
SPARSE_INDEX = {"metric_type": "BM25", "index_type": "SPARSE_INVERTED_INDEX"}
VECTOR_FIELDS = ["dense", "sparse"]

# Milvus Lite 进程内嵌，关闭 pymilvus 默认心跳，避免 too_many_pings
GRPC_OPTIONS = {"grpc.keepalive_time_ms": 2**31 - 1}


def _is_garbled(text: str) -> bool:
    """判断文本是否为乱码。

    - 中文文献页：中文占比 >= 10% 视为正常；
    - 纯英文页（如英文摘要、参考文献）：英文字母占比 >= 50% 视为正常；
    - 其余（中文极少、英文也少，即大量生僻 Unicode 符号）视为乱码。
    """
    if not text or not text.strip():
        return True
    total = len(text)
    # 拦截含大量替换字符（ / U+FFFD）的编码损坏文本
    if text.count("\ufffd") >= 3 or (text.count("\ufffd") / total) >= 0.02:
        return True
    cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    ascii_alpha = sum(1 for c in text if c.isascii() and c.isalpha())
    cjk_ratio = cjk / total
    ascii_ratio = ascii_alpha / total
    if cjk_ratio >= 0.1 or ascii_ratio >= 0.5:
        return False
    return True


def _extract_pdf_pages(path: str) -> List[Tuple[int, str]]:
    """提取单个 PDF 每页文本，返回 [(页码, 文本), ...]，跳过空白页和乱码页。"""
    reader = PdfReader(path)
    pages: List[Tuple[int, str]] = []
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if text and not _is_garbled(text):
            pages.append((i + 1, text))
    return pages


def prepare_documents(pdf_dir: str = None) -> List[Document]:
    """读取目录下 PDF 医学文献，按语义边界切片，转成带元数据的 Document 列表。"""
    pdf_dir = pdf_dir or str(PDF_DATA_DIR)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
        length_function=len,
    )

    pdf_files = sorted(f for f in os.listdir(pdf_dir) if f.lower().endswith(".pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"目录 {pdf_dir} 下没有找到任何 PDF 文件")

    docs: List[Document] = []
    for filename in pdf_files:
        path = os.path.join(pdf_dir, filename)
        pages = _extract_pdf_pages(path)
        if not pages:
            print(f"[警告] {filename} 未提取到文字，可能是扫描版 PDF，跳过（需先 OCR）")
            continue
        for page_no, text in pages:
            for chunk in splitter.split_text(text):
                docs.append(
                    Document(
                        page_content=chunk,
                        metadata={
                            "doc_id": str(uuid.uuid4()),
                            "source": filename,
                            "page": page_no,
                        },
                    )
                )
    return docs


class MilvusVectorStore:
    """Milvus 向量库封装：dense + sparse 双字段，默认 dense 单路检索。"""

    def __init__(self, uri: str = None):
        self.uri = uri or MILVUS_CONFIG["uri"]
        self.embeddings = create_embeddings()
        self.vectorstore = None

    def create(self, docs: List[Document], drop_old: bool = False):
        """从文档新建向量库（首批建 schema，其余分批写入）。"""
        if not docs:
            raise ValueError("没有可写入的文档")
        init_docs = docs[:10]
        self.vectorstore = Milvus.from_documents(
            documents=init_docs,
            embedding=self.embeddings,
            collection_name=COLLECTION_NAME,
            builtin_function=BM25BuiltInFunction(),
            index_params=[DENSE_INDEX, SPARSE_INDEX],
            vector_field=VECTOR_FIELDS,
            connection_args={"uri": self.uri, "grpc_options": GRPC_OPTIONS},
            consistency_level="Bounded",
            drop_old=drop_old,
        )

        batch_size = 200
        for i in range(10, len(docs), batch_size):
            self.vectorstore.add_documents(docs[i : i + batch_size])
            print(f"已写入 {min(i + batch_size, len(docs))}/{len(docs)} 条")

        # 建库后切回 dense 单路加载
        return self.load()

    def load(self):
        """加载已存在的向量库（dense 单字段 或 hybrid 双字段）。"""
        if RETRIEVAL_MODE == "hybrid":
            self.vectorstore = Milvus(
                embedding_function=self.embeddings,
                collection_name=COLLECTION_NAME,
                vector_field=["dense", "sparse"],
                builtin_function=BM25BuiltInFunction(),
                index_params=[DENSE_INDEX, SPARSE_INDEX],
                connection_args={"uri": self.uri, "grpc_options": GRPC_OPTIONS},
            )
        else:
            self.vectorstore = Milvus(
                embedding_function=self.embeddings,
                collection_name=COLLECTION_NAME,
                vector_field="dense",
                index_params=[DENSE_INDEX],
                connection_args={"uri": self.uri, "grpc_options": GRPC_OPTIONS},
            )
        return self.vectorstore

    def search(
        self, query: str, k: int = 10, score_threshold: float = None
    ) -> List[Document]:
        """检索并按相似度阈值过滤无关结果。

        dense 模式：IP 内积（归一化后等价余弦相似度，范围 [-1, 1]）。
        分数写入 doc.metadata["score"]；低于阈值直接丢弃。
        """
        threshold = SEARCH_SCORE_THRESHOLD if score_threshold is None else score_threshold
        if RETRIEVAL_MODE == "hybrid":
            results = self.vectorstore.similarity_search_with_score(
                query,
                k=k,
                ranker_type="weighted",
                ranker_params={"weights": HYBRID_WEIGHTS},
            )
        else:
            results = self.vectorstore.similarity_search_with_score(query, k=k)

        docs: List[Document] = []
        for doc, score in results:
            if threshold is not None and score < threshold:
                continue
            doc.metadata = {**doc.metadata, "score": round(score, 4)}
            docs.append(doc)
        return docs

    def count(self) -> int:
        """返回向量库条目数（-1 表示无法获取）。"""
        if self.vectorstore is None:
            return 0
        try:
            stats = self.vectorstore._milvus_client.get_collection_stats(COLLECTION_NAME)
            return stats.get("row_count", 0)
        except Exception:  # noqa: BLE001
            try:
                return int(self.vectorstore.col.num_entities)
            except Exception:  # noqa: BLE001
                return -1

    # ---------- 向量库管理（管理后台用） ----------

    def list_items(
        self,
        source: Optional[str] = None,
        keyword: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict:
        """查询向量库条目（按 source 精确 / keyword 模糊 筛选 + 分页）。"""
        if self.vectorstore is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        client = self.vectorstore._milvus_client
        filters: List[str] = []
        if source:
            filters.append(f'source == "{_q(source)}"')
        if keyword:
            filters.append(f'text like "%{_q(keyword)}%"')
        filter_expr = " and ".join(filters) if filters else ""
        rows = client.query(
            COLLECTION_NAME,
            filter=filter_expr,
            output_fields=["pk", "text", "doc_id", "source", "page"],
            limit=16384,
        )
        total = len(rows)
        offset = (page - 1) * page_size
        items = rows[offset : offset + page_size]
        for it in items:
            it.pop("pk", None)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def list_sources(self) -> List[str]:
        """返回所有来源（source）文件名，去重排序。"""
        if self.vectorstore is None:
            return []
        client = self.vectorstore._milvus_client
        rows = client.query(COLLECTION_NAME, filter="", output_fields=["source"], limit=16384)
        return sorted({r["source"] for r in rows})

    def add_text(self, text: str, source: str, page: int = 0) -> Dict:
        """新增一条文本（自动重新向量化 dense+sparse 后写入）。"""
        text = (text or "").strip()
        if not text:
            raise ValueError("文本不能为空")
        doc = Document(
            page_content=text,
            metadata={"doc_id": str(uuid.uuid4()), "source": source, "page": page},
        )
        self.vectorstore.add_documents([doc])
        self.vectorstore._milvus_client.flush(COLLECTION_NAME)
        return {"ok": True}

    def update_text(self, doc_id: str, text: str) -> Dict:
        """编辑一条文本（删除旧记录 + 重新向量化写入新文本）。"""
        text = (text or "").strip()
        if not text:
            raise ValueError("文本不能为空")
        client = self.vectorstore._milvus_client
        rows = client.query(
            COLLECTION_NAME,
            filter=f'doc_id == "{_q(doc_id)}"',
            output_fields=["source", "page"],
            limit=1,
        )
        if not rows:
            raise ValueError("条目不存在")
        old = rows[0]
        client.delete(COLLECTION_NAME, filter=f'doc_id == "{_q(doc_id)}"')
        # 保持原 doc_id，语义上是「编辑」而非「删了重加」
        doc = Document(
            page_content=text,
            metadata={"doc_id": doc_id, "source": old["source"], "page": old["page"]},
        )
        self.vectorstore.add_documents([doc])
        client.flush(COLLECTION_NAME)
        return {"ok": True}

    def delete_text(self, doc_id: str) -> Optional[Dict]:
        """删除一条文本，返回被删条目（供进回收站）。"""
        client = self.vectorstore._milvus_client
        rows = client.query(
            COLLECTION_NAME,
            filter=f'doc_id == "{_q(doc_id)}"',
            output_fields=["text", "doc_id", "source", "page"],
            limit=1,
        )
        if not rows:
            return None
        data = rows[0]
        client.delete(COLLECTION_NAME, filter=f'doc_id == "{_q(doc_id)}"')
        client.flush(COLLECTION_NAME)
        return data

    def rebuild(self) -> Dict:
        """重建索引：把当前库所有条目重新向量化一遍（保留 text/source/page/doc_id）。"""
        items = self.list_items(page=1, page_size=16384)["items"]
        if not items:
            raise ValueError("向量库为空，无可重建条目")
        docs = [
            Document(
                page_content=it["text"],
                metadata={"doc_id": it["doc_id"], "source": it["source"], "page": it["page"]},
            )
            for it in items
        ]
        self.create(docs, drop_old=True)
        return {"ok": True, "count": len(docs)}


def _q(s: str) -> str:
    """转义 Milvus filter 表达式里的双引号，避免注入破坏表达式。"""
    return str(s).replace('"', '\\"')


_shared_store: Optional[MilvusVectorStore] = None


def get_shared_store() -> MilvusVectorStore:
    """共享的 MilvusVectorStore 单例（已 load）。

    Milvus Lite 单进程锁：问答服务与管理后台同进程运行时，必须复用同一个连接，
    否则第二次连接会 DataDirLockedError。问答 Agent 与管理后台都走这里。
    """
    global _shared_store
    if _shared_store is None:
        _shared_store = MilvusVectorStore()
        _shared_store.load()
    return _shared_store


if __name__ == "__main__":
    print("从 PDF 医学文献构建 RAG 索引 ...")
    all_docs = prepare_documents()
    print(f"共 {len(all_docs)} 条文献切片")
    store = MilvusVectorStore()
    store.create(all_docs, drop_old=True)
    print("索引构建完成。")
