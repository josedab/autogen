"""Configuration classes for VectorMemory."""

from typing import Any, Callable, Dict, Literal, Union

from pydantic import BaseModel, Field
from typing_extensions import Annotated


class SentenceTransformerEmbeddingConfig(BaseModel):
    """Configuration for SentenceTransformer embedding functions.

    Args:
        model_name: Name of the SentenceTransformer model to use.
            Defaults to "all-MiniLM-L6-v2".
    """

    embedding_type: Literal["sentence_transformer"] = "sentence_transformer"
    model_name: str = Field(
        default="all-MiniLM-L6-v2",
        description="SentenceTransformer model name to use"
    )


class OpenAIEmbeddingConfig(BaseModel):
    """Configuration for OpenAI embedding functions.

    Args:
        api_key: OpenAI API key. If empty, will use environment variable.
        model_name: OpenAI embedding model name.
    """

    embedding_type: Literal["openai"] = "openai"
    api_key: str = Field(default="", description="OpenAI API key")
    model_name: str = Field(
        default="text-embedding-3-small",
        description="OpenAI embedding model name"
    )


class CustomEmbeddingConfig(BaseModel):
    """Configuration for custom embedding functions.

    Args:
        function: Callable that takes a list of strings and returns embeddings.
        params: Parameters to pass to the function.
    """

    embedding_type: Literal["custom"] = "custom"
    function: Callable[..., Any] = Field(
        description="Function that generates embeddings"
    )
    params: Dict[str, Any] = Field(
        default_factory=dict,
        description="Parameters to pass to the function"
    )


# Tagged union type for embedding configurations
EmbeddingConfig = Annotated[
    Union[
        SentenceTransformerEmbeddingConfig,
        OpenAIEmbeddingConfig,
        CustomEmbeddingConfig,
    ],
    Field(discriminator="embedding_type"),
]


class VectorMemoryConfig(BaseModel):
    """Configuration for VectorMemory.

    Args:
        collection_name: Name for the memory collection.
        embedding_config: Configuration for the embedding function.
        top_k: Default number of results to return in queries.
        score_threshold: Minimum similarity score threshold (0-1).
        persistence_path: Optional path to persist the vector store.
    """

    collection_name: str = Field(
        default="vector_memory",
        description="Name of the memory collection"
    )
    embedding_config: EmbeddingConfig = Field(
        default_factory=SentenceTransformerEmbeddingConfig,
        description="Configuration for the embedding function"
    )
    top_k: int = Field(
        default=5,
        ge=1,
        description="Default number of results to return"
    )
    score_threshold: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum similarity score threshold"
    )
    persistence_path: str | None = Field(
        default=None,
        description="Optional path to persist the vector store"
    )
