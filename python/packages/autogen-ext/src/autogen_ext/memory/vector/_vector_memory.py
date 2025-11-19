"""Vector-based memory implementation with semantic search capabilities."""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, List

import numpy as np
from autogen_core import CancellationToken, Component
from autogen_core.memory import (
    Memory,
    MemoryContent,
    MemoryItem,
    MemoryMimeType,
    MemoryQueryResult,
    MemoryType,
    UpdateContextResult,
)
from autogen_core.model_context import ChatCompletionContext
from autogen_core.models import ChatCompletionClient, SystemMessage, UserMessage
from typing_extensions import Self

from ._configs import (
    CustomEmbeddingConfig,
    OpenAIEmbeddingConfig,
    SentenceTransformerEmbeddingConfig,
    VectorMemoryConfig,
)

logger = logging.getLogger(__name__)


class VectorMemory(Memory, Component[VectorMemoryConfig]):
    """Vector-based memory implementation with semantic search.

    This memory implementation stores content with vector embeddings and
    retrieves them based on semantic similarity. It supports memory types,
    importance scoring, and automatic forgetting.

    Example:

        .. code-block:: python

            import asyncio
            from autogen_ext.memory.vector import VectorMemory, VectorMemoryConfig
            from autogen_core.memory import MemoryType

            async def main():
                # Create vector memory with default settings
                memory = VectorMemory()

                # Add memories with different types and importance
                await memory.add_item(
                    "The capital of France is Paris",
                    memory_type=MemoryType.SEMANTIC,
                    importance=0.8
                )

                await memory.add_item(
                    "User asked about travel to France on 2025-01-15",
                    memory_type=MemoryType.EPISODIC,
                    importance=0.5
                )

                # Query memories
                results = await memory.query_items(
                    "What do you know about France?",
                    top_k=3
                )

                for item in results:
                    print(f"[{item.relevance:.2f}] {item.content}")

                await memory.close()

            asyncio.run(main())

    Args:
        config: Configuration for the vector memory. If None, uses defaults.
    """

    component_config_schema = VectorMemoryConfig
    component_provider_override = "autogen_ext.memory.vector.VectorMemory"

    def __init__(
        self,
        config: VectorMemoryConfig | None = None,
        llm_client: ChatCompletionClient | None = None
    ) -> None:
        self._config = config or VectorMemoryConfig()
        self._llm_client = llm_client
        self._embedder: Any = None
        self._initialized = False

        # In-memory storage
        self._memories: List[dict] = []
        self._embeddings: List[np.ndarray] = []

    def _ensure_initialized(self) -> None:
        """Ensure the embedding function is initialized."""
        if self._initialized:
            return

        config = self._config.embedding_config

        if isinstance(config, SentenceTransformerEmbeddingConfig):
            try:
                from sentence_transformers import SentenceTransformer
                self._embedder = SentenceTransformer(config.model_name)
            except ImportError as e:
                raise ImportError(
                    "sentence-transformers is required for SentenceTransformer embeddings. "
                    "Install with: pip install sentence-transformers"
                ) from e

        elif isinstance(config, OpenAIEmbeddingConfig):
            try:
                import openai
                api_key = config.api_key or None
                self._embedder = openai.OpenAI(api_key=api_key)
                self._openai_model = config.model_name
            except ImportError as e:
                raise ImportError(
                    "openai is required for OpenAI embeddings. "
                    "Install with: pip install openai"
                ) from e

        elif isinstance(config, CustomEmbeddingConfig):
            self._embedder = config.function

        self._initialized = True

    def _get_embedding(self, text: str) -> np.ndarray:
        """Generate embedding for text."""
        self._ensure_initialized()
        config = self._config.embedding_config

        if isinstance(config, SentenceTransformerEmbeddingConfig):
            embedding = self._embedder.encode([text])[0]
            return np.array(embedding)

        elif isinstance(config, OpenAIEmbeddingConfig):
            response = self._embedder.embeddings.create(
                input=[text],
                model=self._openai_model
            )
            return np.array(response.data[0].embedding)

        elif isinstance(config, CustomEmbeddingConfig):
            result = self._embedder([text], **config.params)
            return np.array(result[0])

        raise ValueError(f"Unsupported embedding config: {type(config)}")

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        """Calculate cosine similarity between two vectors."""
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    async def add_item(
        self,
        content: str,
        *,
        metadata: dict | None = None,
        importance: float = 0.5,
        memory_type: str = MemoryType.SEMANTIC,
        cancellation_token: CancellationToken | None = None
    ) -> str:
        """Add a memory item and return its ID.

        Args:
            content: The text content to store.
            metadata: Optional metadata dictionary.
            importance: Importance score from 0 to 1.
            memory_type: Type of memory (semantic, episodic, etc.).
            cancellation_token: Optional cancellation token.

        Returns:
            The unique ID of the stored memory.
        """
        memory_id = str(uuid.uuid4())
        embedding = self._get_embedding(content)

        memory_data = {
            "id": memory_id,
            "content": content,
            "metadata": metadata or {},
            "importance": max(0.0, min(1.0, importance)),
            "memory_type": memory_type,
            "created_at": datetime.utcnow().isoformat(),
        }

        self._memories.append(memory_data)
        self._embeddings.append(embedding)

        return memory_id

    async def query_items(
        self,
        query: str,
        *,
        top_k: int | None = None,
        memory_type: str | None = None,
        min_relevance: float = 0.0,
        cancellation_token: CancellationToken | None = None
    ) -> List[MemoryItem]:
        """Query memories by semantic similarity.

        Args:
            query: The query text.
            top_k: Maximum number of results to return.
            memory_type: Filter by memory type.
            min_relevance: Minimum relevance score (0-1).
            cancellation_token: Optional cancellation token.

        Returns:
            List of MemoryItem objects sorted by relevance.
        """
        if not self._memories:
            return []

        k = top_k or self._config.top_k
        query_embedding = self._get_embedding(query)

        # Calculate similarities
        results = []
        for i, (memory, embedding) in enumerate(zip(self._memories, self._embeddings)):
            # Apply memory type filter
            if memory_type and memory["memory_type"] != memory_type:
                continue

            similarity = self._cosine_similarity(query_embedding, embedding)

            # Apply minimum relevance filter
            effective_threshold = max(min_relevance, self._config.score_threshold)
            if similarity < effective_threshold:
                continue

            results.append((memory, similarity))

        # Sort by relevance and take top_k
        results.sort(key=lambda x: x[1], reverse=True)
        results = results[:k]

        # Convert to MemoryItem objects
        memory_items = []
        for memory, relevance in results:
            item = MemoryItem(
                id=memory["id"],
                content=memory["content"],
                metadata=memory["metadata"],
                importance=memory["importance"],
                memory_type=memory["memory_type"],
                created_at=datetime.fromisoformat(memory["created_at"]),
                relevance=relevance
            )
            memory_items.append(item)

        return memory_items

    async def forget(
        self,
        *,
        older_than: datetime | None = None,
        importance_below: float | None = None,
        memory_ids: List[str] | None = None,
        cancellation_token: CancellationToken | None = None
    ) -> int:
        """Remove memories matching criteria.

        Args:
            older_than: Remove memories created before this datetime.
            importance_below: Remove memories with importance below this value.
            memory_ids: Specific memory IDs to remove.
            cancellation_token: Optional cancellation token.

        Returns:
            Number of memories removed.
        """
        indices_to_remove = set()

        for i, memory in enumerate(self._memories):
            should_remove = False

            # Check specific IDs
            if memory_ids and memory["id"] in memory_ids:
                should_remove = True

            # Check age
            if older_than:
                created_at = datetime.fromisoformat(memory["created_at"])
                if created_at < older_than:
                    should_remove = True

            # Check importance
            if importance_below is not None and memory["importance"] < importance_below:
                should_remove = True

            if should_remove:
                indices_to_remove.add(i)

        # Remove in reverse order to preserve indices
        for i in sorted(indices_to_remove, reverse=True):
            del self._memories[i]
            del self._embeddings[i]

        return len(indices_to_remove)

    async def summarize(
        self,
        *,
        memory_type: str | None = None,
        max_tokens: int = 500,
        memory_ids: List[str] | None = None,
        cancellation_token: CancellationToken | None = None
    ) -> str:
        """Generate a summary of memories.

        Args:
            memory_type: Filter by memory type.
            max_tokens: Target maximum tokens for summary.
            memory_ids: Specific memory IDs to summarize.
            cancellation_token: Optional cancellation token.

        Returns:
            Summary text of the memories.
        """
        # Filter memories
        memories_to_summarize = []
        for memory in self._memories:
            if memory_ids and memory["id"] not in memory_ids:
                continue
            if memory_type and memory["memory_type"] != memory_type:
                continue
            memories_to_summarize.append(memory)

        if not memories_to_summarize:
            return ""

        # If no LLM client, just concatenate
        if not self._llm_client:
            return "\n".join([m["content"] for m in memories_to_summarize])

        # Use LLM to summarize
        memory_texts = "\n".join([f"- {m['content']}" for m in memories_to_summarize])
        prompt = f"""Summarize the following memories concisely in approximately {max_tokens} tokens:

{memory_texts}

Summary:"""

        try:
            result = await self._llm_client.create(
                messages=[UserMessage(content=prompt, source="system")],
                cancellation_token=cancellation_token
            )
            if hasattr(result.content, '__str__'):
                return str(result.content)
            return result.content
        except Exception as e:
            logger.warning(f"Failed to summarize with LLM: {e}")
            return "\n".join([m["content"] for m in memories_to_summarize])

    async def count(self) -> int:
        """Return the number of memories stored."""
        return len(self._memories)

    # Implement base Memory interface methods

    async def update_context(
        self,
        model_context: ChatCompletionContext,
    ) -> UpdateContextResult:
        """Update model context with relevant memories."""
        messages = await model_context.get_messages()
        if not messages:
            return UpdateContextResult(memories=MemoryQueryResult(results=[]))

        # Extract query from last message
        last_message = messages[-1]
        query_text = last_message.content if isinstance(last_message.content, str) else str(last_message)

        # Query memories
        items = await self.query_items(query_text)

        # Convert to MemoryContent for compatibility
        memory_contents = []
        for item in items:
            content = MemoryContent(
                content=item.content,
                mime_type=MemoryMimeType.TEXT,
                metadata={
                    **item.metadata,
                    "id": item.id,
                    "importance": item.importance,
                    "memory_type": item.memory_type,
                    "relevance": item.relevance,
                }
            )
            memory_contents.append(content)

        if memory_contents:
            # Format results for context
            memory_strings = [
                f"{i}. [{m.metadata.get('relevance', 0):.2f}] {str(m.content)}"
                for i, m in enumerate(memory_contents, 1)
            ]
            memory_context = "\nRelevant memory content:\n" + "\n".join(memory_strings)
            await model_context.add_message(SystemMessage(content=memory_context))

        return UpdateContextResult(memories=MemoryQueryResult(results=memory_contents))

    async def query(
        self,
        query: str | MemoryContent,
        cancellation_token: CancellationToken | None = None,
        **kwargs: Any,
    ) -> MemoryQueryResult:
        """Query memories (base interface method)."""
        query_text = query if isinstance(query, str) else str(query.content)

        items = await self.query_items(
            query_text,
            top_k=kwargs.get("top_k"),
            memory_type=kwargs.get("memory_type"),
            min_relevance=kwargs.get("min_relevance", 0.0),
            cancellation_token=cancellation_token
        )

        # Convert to MemoryContent
        results = []
        for item in items:
            content = MemoryContent(
                content=item.content,
                mime_type=MemoryMimeType.TEXT,
                metadata={
                    **item.metadata,
                    "id": item.id,
                    "importance": item.importance,
                    "memory_type": item.memory_type,
                    "relevance": item.relevance,
                }
            )
            results.append(content)

        return MemoryQueryResult(results=results)

    async def add(
        self,
        content: MemoryContent,
        cancellation_token: CancellationToken | None = None
    ) -> None:
        """Add memory content (base interface method)."""
        text = str(content.content)
        metadata = content.metadata or {}

        await self.add_item(
            text,
            metadata=metadata,
            importance=metadata.get("importance", 0.5),
            memory_type=metadata.get("memory_type", MemoryType.SEMANTIC),
            cancellation_token=cancellation_token
        )

    async def clear(self) -> None:
        """Clear all memories."""
        self._memories = []
        self._embeddings = []

    async def close(self) -> None:
        """Clean up resources."""
        self._memories = []
        self._embeddings = []
        self._embedder = None
        self._initialized = False

    def _to_config(self) -> VectorMemoryConfig:
        """Serialize configuration."""
        return self._config

    @classmethod
    def _from_config(cls, config: VectorMemoryConfig) -> Self:
        """Deserialize configuration."""
        return cls(config=config)
