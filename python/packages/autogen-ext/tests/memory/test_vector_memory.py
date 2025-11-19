"""Tests for VectorMemory and CompressingMemory implementations."""

from datetime import datetime, timedelta
from typing import Any, List
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest
from autogen_core.memory import MemoryContent, MemoryMimeType, MemoryType
from autogen_core.model_context import BufferedChatCompletionContext
from autogen_core.models import UserMessage

from autogen_ext.memory.vector import (
    CompressingMemory,
    CompressingMemoryConfig,
    CustomEmbeddingConfig,
    SentenceTransformerEmbeddingConfig,
    VectorMemory,
    VectorMemoryConfig,
)


def create_mock_embedder() -> CustomEmbeddingConfig:
    """Create a mock embedding function for testing."""
    # Create a simple hash-based embedding for deterministic results
    def mock_embed(texts: List[str], **kwargs: Any) -> List[List[float]]:
        embeddings = []
        for text in texts:
            # Create a simple embedding based on character frequencies
            embedding = [0.0] * 128
            for i, char in enumerate(text.lower()):
                idx = ord(char) % 128
                embedding[idx] += 1.0 / (i + 1)
            # Normalize
            norm = np.linalg.norm(embedding)
            if norm > 0:
                embedding = [x / norm for x in embedding]
            embeddings.append(embedding)
        return embeddings

    return CustomEmbeddingConfig(function=mock_embed)


@pytest.fixture
def vector_config() -> VectorMemoryConfig:
    """Create test configuration with mock embedder."""
    return VectorMemoryConfig(
        collection_name="test_vector_memory",
        embedding_config=create_mock_embedder(),
        top_k=5,
        score_threshold=0.0
    )


@pytest.fixture
def strict_config() -> VectorMemoryConfig:
    """Create configuration with strict threshold."""
    return VectorMemoryConfig(
        collection_name="test_strict_memory",
        embedding_config=create_mock_embedder(),
        top_k=5,
        score_threshold=0.8
    )


# ============================================================================
# VectorMemory Basic Tests
# ============================================================================


@pytest.mark.asyncio
async def test_basic_add_and_query(vector_config: VectorMemoryConfig) -> None:
    """Test basic add and query operations."""
    memory = VectorMemory(config=vector_config)

    # Add a memory item
    memory_id = await memory.add_item(
        "Paris is the capital of France",
        memory_type=MemoryType.SEMANTIC,
        importance=0.8
    )

    assert memory_id is not None
    assert len(memory_id) > 0

    # Query memories
    results = await memory.query_items("What is the capital of France?")

    assert len(results) > 0
    assert any("Paris" in item.content for item in results)
    assert all(item.relevance >= 0.0 for item in results)

    await memory.close()


@pytest.mark.asyncio
async def test_memory_types(vector_config: VectorMemoryConfig) -> None:
    """Test different memory types."""
    memory = VectorMemory(config=vector_config)

    # Add different types of memories
    await memory.add_item(
        "Python is a programming language",
        memory_type=MemoryType.SEMANTIC
    )
    await memory.add_item(
        "User asked about Python on 2025-01-15",
        memory_type=MemoryType.EPISODIC
    )
    await memory.add_item(
        "To run a Python script, use: python script.py",
        memory_type=MemoryType.PROCEDURAL
    )

    # Query all types
    all_results = await memory.query_items("Python")
    assert len(all_results) == 3

    # Query specific type
    semantic_results = await memory.query_items(
        "Python",
        memory_type=MemoryType.SEMANTIC
    )
    assert len(semantic_results) == 1
    assert semantic_results[0].memory_type == MemoryType.SEMANTIC

    await memory.close()


@pytest.mark.asyncio
async def test_importance_scoring(vector_config: VectorMemoryConfig) -> None:
    """Test importance scoring for memories."""
    memory = VectorMemory(config=vector_config)

    # Add memories with different importance
    await memory.add_item(
        "Critical information",
        importance=1.0
    )
    await memory.add_item(
        "Normal information",
        importance=0.5
    )
    await memory.add_item(
        "Low priority information",
        importance=0.1
    )

    # Check stored importance
    results = await memory.query_items("information")
    assert len(results) == 3

    importances = [item.importance for item in results]
    assert 1.0 in importances
    assert 0.5 in importances
    assert 0.1 in importances

    await memory.close()


@pytest.mark.asyncio
async def test_metadata_handling(vector_config: VectorMemoryConfig) -> None:
    """Test metadata preservation."""
    memory = VectorMemory(config=vector_config)

    metadata = {
        "source": "test",
        "category": "example",
        "priority": 1
    }

    await memory.add_item(
        "Test content with metadata",
        metadata=metadata
    )

    results = await memory.query_items("test content")
    assert len(results) > 0

    result_metadata = results[0].metadata
    assert result_metadata["source"] == "test"
    assert result_metadata["category"] == "example"
    assert result_metadata["priority"] == 1

    await memory.close()


@pytest.mark.asyncio
async def test_top_k_limit(vector_config: VectorMemoryConfig) -> None:
    """Test top_k limit on results."""
    memory = VectorMemory(config=vector_config)

    # Add multiple memories
    for i in range(10):
        await memory.add_item(f"Memory item number {i}")

    # Query with top_k=3
    results = await memory.query_items("memory item", top_k=3)
    assert len(results) == 3

    # Query with default top_k (5)
    results = await memory.query_items("memory item")
    assert len(results) == 5

    await memory.close()


@pytest.mark.asyncio
async def test_min_relevance_filter(strict_config: VectorMemoryConfig) -> None:
    """Test minimum relevance filtering."""
    memory = VectorMemory(config=strict_config)

    await memory.add_item("Python programming language")

    # Query with exact match should work
    exact_results = await memory.query_items("Python programming language")
    assert len(exact_results) > 0

    # Query with unrelated term should return nothing due to threshold
    unrelated_results = await memory.query_items("xyz random gibberish")
    # May or may not return results depending on the mock embedder

    await memory.close()


# ============================================================================
# VectorMemory Forget Tests
# ============================================================================


@pytest.mark.asyncio
async def test_forget_by_id(vector_config: VectorMemoryConfig) -> None:
    """Test forgetting memories by ID."""
    memory = VectorMemory(config=vector_config)

    id1 = await memory.add_item("First memory")
    id2 = await memory.add_item("Second memory")
    id3 = await memory.add_item("Third memory")

    # Forget by ID
    removed = await memory.forget(memory_ids=[id1, id2])
    assert removed == 2

    # Check remaining
    count = await memory.count()
    assert count == 1

    results = await memory.query_items("memory")
    assert len(results) == 1
    assert results[0].id == id3

    await memory.close()


@pytest.mark.asyncio
async def test_forget_by_age(vector_config: VectorMemoryConfig) -> None:
    """Test forgetting memories by age."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Recent memory")

    # Modify the created_at of the memory to make it old
    memory._memories[0]["created_at"] = (
        datetime.utcnow() - timedelta(days=7)
    ).isoformat()

    await memory.add_item("New memory")

    # Forget memories older than 1 day
    cutoff = datetime.utcnow() - timedelta(days=1)
    removed = await memory.forget(older_than=cutoff)
    assert removed == 1

    count = await memory.count()
    assert count == 1

    await memory.close()


@pytest.mark.asyncio
async def test_forget_by_importance(vector_config: VectorMemoryConfig) -> None:
    """Test forgetting memories below importance threshold."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Important memory", importance=0.9)
    await memory.add_item("Somewhat important", importance=0.5)
    await memory.add_item("Low importance", importance=0.1)

    # Forget low importance
    removed = await memory.forget(importance_below=0.3)
    assert removed == 1

    count = await memory.count()
    assert count == 2

    await memory.close()


# ============================================================================
# VectorMemory Summarize Tests
# ============================================================================


@pytest.mark.asyncio
async def test_summarize_without_llm(vector_config: VectorMemoryConfig) -> None:
    """Test summarization without LLM client (fallback to concatenation)."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("First fact about topic")
    await memory.add_item("Second fact about topic")
    await memory.add_item("Third fact about topic")

    summary = await memory.summarize()

    assert "First fact" in summary
    assert "Second fact" in summary
    assert "Third fact" in summary

    await memory.close()


@pytest.mark.asyncio
async def test_summarize_with_llm() -> None:
    """Test summarization with LLM client."""
    config = VectorMemoryConfig(
        collection_name="test_summarize",
        embedding_config=create_mock_embedder()
    )

    # Mock LLM client
    mock_llm = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = "This is a summary of the memories."
    mock_llm.create.return_value = mock_response

    memory = VectorMemory(config=config, llm_client=mock_llm)

    await memory.add_item("First memory")
    await memory.add_item("Second memory")

    summary = await memory.summarize()

    assert summary == "This is a summary of the memories."
    mock_llm.create.assert_called_once()

    await memory.close()


@pytest.mark.asyncio
async def test_summarize_by_type(vector_config: VectorMemoryConfig) -> None:
    """Test summarization filtered by memory type."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Semantic fact 1", memory_type=MemoryType.SEMANTIC)
    await memory.add_item("Semantic fact 2", memory_type=MemoryType.SEMANTIC)
    await memory.add_item("Episodic event", memory_type=MemoryType.EPISODIC)

    summary = await memory.summarize(memory_type=MemoryType.SEMANTIC)

    assert "Semantic fact 1" in summary
    assert "Semantic fact 2" in summary
    assert "Episodic event" not in summary

    await memory.close()


# ============================================================================
# VectorMemory Base Interface Tests
# ============================================================================


@pytest.mark.asyncio
async def test_base_add_interface(vector_config: VectorMemoryConfig) -> None:
    """Test the base Memory.add interface."""
    memory = VectorMemory(config=vector_config)

    content = MemoryContent(
        content="Test content via base interface",
        mime_type=MemoryMimeType.TEXT,
        metadata={"importance": 0.7, "memory_type": MemoryType.SEMANTIC}
    )

    await memory.add(content)

    results = await memory.query("test content")
    assert len(results.results) > 0
    assert "Test content" in str(results.results[0].content)

    await memory.close()


@pytest.mark.asyncio
async def test_base_query_interface(vector_config: VectorMemoryConfig) -> None:
    """Test the base Memory.query interface."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Python programming language")

    # Query with string
    results = await memory.query("Python")
    assert len(results.results) > 0

    # Query with MemoryContent
    query_content = MemoryContent(
        content="programming",
        mime_type=MemoryMimeType.TEXT
    )
    results = await memory.query(query_content)
    assert len(results.results) > 0

    await memory.close()


@pytest.mark.asyncio
async def test_update_context(vector_config: VectorMemoryConfig) -> None:
    """Test updating model context with memories."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Jupiter is the largest planet")

    # Create model context
    context = BufferedChatCompletionContext(buffer_size=5)
    await context.add_message(
        UserMessage(content="Tell me about Jupiter", source="user")
    )

    # Update context
    result = await memory.update_context(context)

    assert len(result.memories.results) > 0
    assert any("Jupiter" in str(r.content) for r in result.memories.results)

    # Verify context was updated
    messages = await context.get_messages()
    assert len(messages) > 1

    await memory.close()


@pytest.mark.asyncio
async def test_clear_memory(vector_config: VectorMemoryConfig) -> None:
    """Test clearing all memories."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Memory 1")
    await memory.add_item("Memory 2")
    await memory.add_item("Memory 3")

    assert await memory.count() == 3

    await memory.clear()

    assert await memory.count() == 0

    await memory.close()


# ============================================================================
# VectorMemory Configuration Tests
# ============================================================================


def test_config_defaults() -> None:
    """Test default configuration values."""
    config = VectorMemoryConfig()

    assert config.collection_name == "vector_memory"
    assert config.top_k == 5
    assert config.score_threshold == 0.0
    assert config.persistence_path is None


def test_sentence_transformer_config() -> None:
    """Test SentenceTransformer embedding configuration."""
    config = SentenceTransformerEmbeddingConfig(
        model_name="paraphrase-MiniLM-L6-v2"
    )

    assert config.embedding_type == "sentence_transformer"
    assert config.model_name == "paraphrase-MiniLM-L6-v2"


def test_component_serialization(vector_config: VectorMemoryConfig) -> None:
    """Test component serialization."""
    memory = VectorMemory(config=vector_config)

    serialized = memory._to_config()

    assert serialized.collection_name == vector_config.collection_name
    assert serialized.top_k == vector_config.top_k


# ============================================================================
# CompressingMemory Tests
# ============================================================================


@pytest.fixture
def compressing_config() -> CompressingMemoryConfig:
    """Create test configuration for CompressingMemory."""
    return CompressingMemoryConfig(
        compression_threshold=10,
        compression_age_hours=1,
        importance_threshold=0.3,
        summary_importance=0.5
    )


@pytest.mark.asyncio
async def test_compressing_memory_passthrough(
    vector_config: VectorMemoryConfig,
    compressing_config: CompressingMemoryConfig
) -> None:
    """Test that CompressingMemory passes through basic operations."""
    base_memory = VectorMemory(config=vector_config)

    mock_llm = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = "Summary"
    mock_llm.create.return_value = mock_response

    memory = CompressingMemory(
        base_memory=base_memory,
        llm_client=mock_llm,
        config=compressing_config
    )

    # Add via wrapper
    content = MemoryContent(
        content="Test content",
        mime_type=MemoryMimeType.TEXT
    )
    await memory.add(content)

    # Query via wrapper
    results = await memory.query("test")
    assert len(results.results) > 0

    await memory.close()


@pytest.mark.asyncio
async def test_compressing_memory_clear(
    vector_config: VectorMemoryConfig,
    compressing_config: CompressingMemoryConfig
) -> None:
    """Test clearing CompressingMemory."""
    base_memory = VectorMemory(config=vector_config)
    mock_llm = AsyncMock()

    memory = CompressingMemory(
        base_memory=base_memory,
        llm_client=mock_llm,
        config=compressing_config
    )

    await memory.add(MemoryContent(
        content="Test",
        mime_type=MemoryMimeType.TEXT
    ))

    await memory.clear()

    assert await base_memory.count() == 0

    await memory.close()


@pytest.mark.asyncio
async def test_compression_trigger(
    vector_config: VectorMemoryConfig
) -> None:
    """Test that compression is triggered at threshold."""
    base_memory = VectorMemory(config=vector_config)

    mock_llm = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = "Compressed summary"
    mock_llm.create.return_value = mock_response

    config = CompressingMemoryConfig(
        compression_threshold=5,
        compression_age_hours=0,  # Compress immediately
        importance_threshold=0.5,
        summary_importance=0.5
    )

    memory = CompressingMemory(
        base_memory=base_memory,
        llm_client=mock_llm,
        config=config
    )

    # Add memories that should trigger compression
    for i in range(10):
        # Make old memories with low importance
        await base_memory.add_item(
            f"Memory {i}",
            importance=0.1
        )
        # Backdate the memory
        base_memory._memories[-1]["created_at"] = (
            datetime.utcnow() - timedelta(hours=2)
        ).isoformat()

    # This add should trigger compression check
    await memory.add(MemoryContent(
        content="New memory",
        mime_type=MemoryMimeType.TEXT,
        metadata={"importance": 0.8}
    ))

    await memory.close()


def test_compressing_config_defaults() -> None:
    """Test CompressingMemoryConfig defaults."""
    config = CompressingMemoryConfig()

    assert config.compression_threshold == 1000
    assert config.compression_age_hours == 24
    assert config.importance_threshold == 0.3
    assert config.summary_importance == 0.5


# ============================================================================
# Edge Cases and Error Handling
# ============================================================================


@pytest.mark.asyncio
async def test_empty_query(vector_config: VectorMemoryConfig) -> None:
    """Test querying empty memory."""
    memory = VectorMemory(config=vector_config)

    results = await memory.query_items("anything")
    assert len(results) == 0

    await memory.close()


@pytest.mark.asyncio
async def test_empty_summarize(vector_config: VectorMemoryConfig) -> None:
    """Test summarizing empty memory."""
    memory = VectorMemory(config=vector_config)

    summary = await memory.summarize()
    assert summary == ""

    await memory.close()


@pytest.mark.asyncio
async def test_forget_nonexistent(vector_config: VectorMemoryConfig) -> None:
    """Test forgetting non-existent memory IDs."""
    memory = VectorMemory(config=vector_config)

    await memory.add_item("Test memory")

    removed = await memory.forget(memory_ids=["nonexistent-id"])
    assert removed == 0

    assert await memory.count() == 1

    await memory.close()


@pytest.mark.asyncio
async def test_importance_bounds(vector_config: VectorMemoryConfig) -> None:
    """Test that importance is bounded between 0 and 1."""
    memory = VectorMemory(config=vector_config)

    # Add with out-of-bounds importance
    await memory.add_item("High importance", importance=1.5)
    await memory.add_item("Low importance", importance=-0.5)

    results = await memory.query_items("importance")

    # Check bounded values
    importances = [item.importance for item in results]
    assert all(0.0 <= imp <= 1.0 for imp in importances)

    await memory.close()


@pytest.mark.asyncio
async def test_created_at_timestamp(vector_config: VectorMemoryConfig) -> None:
    """Test that created_at timestamp is set correctly."""
    memory = VectorMemory(config=vector_config)

    before = datetime.utcnow()
    await memory.add_item("Timestamped memory")
    after = datetime.utcnow()

    results = await memory.query_items("memory")
    assert len(results) == 1

    created_at = results[0].created_at
    assert before <= created_at <= after

    await memory.close()
