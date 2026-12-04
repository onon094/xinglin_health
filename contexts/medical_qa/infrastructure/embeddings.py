# -*- coding: utf-8 -*-
"""基础设施层：向量化模型封装（BGE-M3）。

- 实现 LangChain Embeddings 接口（embed_documents / embed_query），供 Milvus 使用。
- 向量做归一化，使 Milvus 的 IP（内积）等价于余弦相似度，便于设阈值。
"""
from typing import List

from langchain_core.embeddings import Embeddings
from sentence_transformers import SentenceTransformer

from ..config import EMBEDDING_MODEL


class BgeM3Embeddings(Embeddings):
    """BGE-M3 稠密向量封装（dense 1024 维，归一化）。"""

    def __init__(self, model_path: str = EMBEDDING_MODEL):
        self.model = SentenceTransformer(model_path)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._encode(texts)

    def embed_query(self, text: str) -> List[float]:
        return self._encode([text])[0]

    def _encode(self, texts: List[str]) -> List[List[float]]:
        vecs = self.model.encode(
            list(texts), normalize_embeddings=True, show_progress_bar=False
        )
        return [v.tolist() for v in vecs]


_EMBEDDINGS: BgeM3Embeddings = None


def create_embeddings() -> BgeM3Embeddings:
    """单例创建（模型加载较重，只加载一次）。"""
    global _EMBEDDINGS
    if _EMBEDDINGS is None:
        _EMBEDDINGS = BgeM3Embeddings()
    return _EMBEDDINGS
