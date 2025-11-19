"""Vector-based memory implementation with semantic search capabilities."""

from ._compressing_memory import CompressingMemory, CompressingMemoryConfig
from ._configs import (
    CustomEmbeddingConfig,
    EmbeddingConfig,
    OpenAIEmbeddingConfig,
    SentenceTransformerEmbeddingConfig,
    VectorMemoryConfig,
)
from ._vector_memory import VectorMemory

__all__ = [
    "VectorMemory",
    "VectorMemoryConfig",
    "CompressingMemory",
    "CompressingMemoryConfig",
    "EmbeddingConfig",
    "SentenceTransformerEmbeddingConfig",
    "OpenAIEmbeddingConfig",
    "CustomEmbeddingConfig",
]
