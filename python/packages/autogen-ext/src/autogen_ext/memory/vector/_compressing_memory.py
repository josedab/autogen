"""Memory wrapper that automatically compresses old entries."""

import logging
from datetime import datetime, timedelta
from typing import Any

from autogen_core import CancellationToken, Component
from autogen_core.memory import (
    Memory,
    MemoryContent,
    MemoryQueryResult,
    MemoryType,
    UpdateContextResult,
)
from autogen_core.model_context import ChatCompletionContext
from autogen_core.models import ChatCompletionClient
from pydantic import BaseModel, Field
from typing_extensions import Self

from ._vector_memory import VectorMemory

logger = logging.getLogger(__name__)


class CompressingMemoryConfig(BaseModel):
    """Configuration for CompressingMemory.

    Args:
        compression_threshold: Number of memories that triggers compression.
        compression_age_hours: Age in hours after which memories are compressed.
        importance_threshold: Importance below which memories are compressed.
        summary_importance: Importance score for compressed summaries.
    """

    compression_threshold: int = Field(
        default=1000,
        ge=10,
        description="Number of memories that triggers compression"
    )
    compression_age_hours: int = Field(
        default=24,
        ge=1,
        description="Age in hours after which memories are compressed"
    )
    importance_threshold: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Importance below which memories are compressed"
    )
    summary_importance: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Importance score for compressed summaries"
    )


class CompressingMemory(Memory, Component[CompressingMemoryConfig]):
    """Memory that automatically compresses old entries.

    This memory wrapper monitors the number of stored memories and
    automatically compresses older, low-importance entries into summaries
    when a threshold is reached. This helps maintain memory efficiency
    while preserving important information.

    Example:

        .. code-block:: python

            import asyncio
            from autogen_ext.memory.vector import VectorMemory, CompressingMemory
            from autogen_ext.models.openai import OpenAIChatCompletionClient

            async def main():
                # Create base memory
                base_memory = VectorMemory()

                # Create summarization client
                llm_client = OpenAIChatCompletionClient(model="gpt-4")

                # Create compressing memory
                memory = CompressingMemory(
                    base_memory=base_memory,
                    llm_client=llm_client,
                    compression_threshold=500
                )

                # Use normally - compression happens automatically
                for i in range(1000):
                    await memory.add(
                        MemoryContent(
                            content=f"Memory item {i}",
                            mime_type="text/plain",
                            metadata={"importance": 0.1}
                        )
                    )

                await memory.close()

            asyncio.run(main())

    Args:
        base_memory: The underlying memory implementation to wrap.
        llm_client: LLM client for generating summaries.
        compression_threshold: Number of memories that triggers compression.
        config: Optional configuration object.
    """

    component_config_schema = CompressingMemoryConfig
    component_provider_override = "autogen_ext.memory.vector.CompressingMemory"

    def __init__(
        self,
        base_memory: VectorMemory,
        llm_client: ChatCompletionClient,
        compression_threshold: int = 1000,
        config: CompressingMemoryConfig | None = None
    ) -> None:
        self._base = base_memory
        self._llm = llm_client
        self._config = config or CompressingMemoryConfig(
            compression_threshold=compression_threshold
        )

    async def _check_and_compress(self) -> None:
        """Check if compression is needed and perform it."""
        count = await self._base.count()

        if count > self._config.compression_threshold:
            await self._compress()

    async def _compress(self) -> None:
        """Compress older, low-importance memories into summaries."""
        # Calculate cutoff time
        cutoff_time = datetime.utcnow() - timedelta(
            hours=self._config.compression_age_hours
        )

        # Query for old, low-importance memories
        old_memories = await self._base.query_items(
            "",  # Empty query gets all
            top_k=100,
        )

        # Filter by age and importance
        memories_to_compress = [
            m for m in old_memories
            if m.created_at < cutoff_time
            and m.importance < self._config.importance_threshold
        ]

        if len(memories_to_compress) < 10:
            # Not enough memories to compress
            return

        # Get memory IDs
        memory_ids = [m.id for m in memories_to_compress]

        # Generate summary
        summary = await self._base.summarize(memory_ids=memory_ids)

        if summary:
            # Remove old memories
            await self._base.forget(memory_ids=memory_ids)

            # Add summary as new memory
            await self._base.add_item(
                summary,
                importance=self._config.summary_importance,
                memory_type=MemoryType.SEMANTIC,
                metadata={"compressed": True, "original_count": len(memory_ids)}
            )

            logger.info(
                f"Compressed {len(memory_ids)} memories into summary"
            )

    async def update_context(
        self,
        model_context: ChatCompletionContext,
    ) -> UpdateContextResult:
        """Update model context with relevant memories."""
        return await self._base.update_context(model_context)

    async def query(
        self,
        query: str | MemoryContent,
        cancellation_token: CancellationToken | None = None,
        **kwargs: Any,
    ) -> MemoryQueryResult:
        """Query memories."""
        return await self._base.query(query, cancellation_token, **kwargs)

    async def add(
        self,
        content: MemoryContent,
        cancellation_token: CancellationToken | None = None
    ) -> None:
        """Add memory and check for compression."""
        await self._base.add(content, cancellation_token)
        await self._check_and_compress()

    async def clear(self) -> None:
        """Clear all memories."""
        await self._base.clear()

    async def close(self) -> None:
        """Clean up resources."""
        await self._base.close()

    def _to_config(self) -> CompressingMemoryConfig:
        """Serialize configuration."""
        return self._config

    @classmethod
    def _from_config(cls, config: CompressingMemoryConfig) -> Self:
        """Deserialize configuration.

        Note: This requires the base_memory and llm_client to be provided
        separately as they cannot be serialized.
        """
        raise NotImplementedError(
            "CompressingMemory cannot be deserialized from config alone. "
            "Use the constructor with base_memory and llm_client."
        )
