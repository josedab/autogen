# RFC-0005: Enhanced Memory System

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Enhance the memory system with standardized interfaces for vector storage, semantic search, episodic memory, and automatic summarization. This enables more sophisticated RAG patterns and long-term agent memory.

## Motivation

### Current State

AutoGen has basic memory support:

```python
# Current Memory protocol
class Memory(Protocol):
    async def add(self, content: MemoryContent, cancellation_token) -> None: ...
    async def query(self, query, cancellation_token) -> MemoryQueryResult: ...
```

Implementations exist for Chroma, Redis, and Mem0, but:

### Problems

1. **No semantic search**: Basic string matching only
2. **No memory types**: All memories treated equally
3. **No summarization**: Long histories fill context
4. **No forgetting**: Memories accumulate indefinitely
5. **No episodic memory**: Can't recall specific interactions

### User Needs

Users building RAG applications need:
- Vector similarity search
- Memory importance scoring
- Automatic compression
- Contextual retrieval

## Detailed Design

### Enhanced Memory Protocol

```python
# autogen_core/memory/protocol.py

class Memory(Protocol):
    """Enhanced memory interface."""

    async def add(
        self,
        content: str,
        *,
        metadata: dict | None = None,
        importance: float = 0.5,
        memory_type: str = "semantic",
        cancellation_token: CancellationToken
    ) -> str:
        """Add a memory and return its ID."""
        ...

    async def query(
        self,
        query: str,
        *,
        top_k: int = 5,
        memory_type: str | None = None,
        min_relevance: float = 0.0,
        cancellation_token: CancellationToken
    ) -> list[MemoryItem]:
        """Query memories by semantic similarity."""
        ...

    async def forget(
        self,
        *,
        older_than: datetime | None = None,
        importance_below: float | None = None,
        memory_ids: list[str] | None = None
    ) -> int:
        """Remove memories matching criteria."""
        ...

    async def summarize(
        self,
        *,
        memory_type: str | None = None,
        max_tokens: int = 500
    ) -> str:
        """Generate summary of memories."""
        ...

class MemoryItem(BaseModel):
    id: str
    content: str
    metadata: dict
    importance: float
    memory_type: str
    created_at: datetime
    relevance: float  # Query relevance score
```

### Memory Types

```python
class MemoryType:
    SEMANTIC = "semantic"    # Facts, knowledge
    EPISODIC = "episodic"    # Specific events
    PROCEDURAL = "procedural"  # How to do things
    WORKING = "working"      # Current context
```

### Vector Store Backend

```python
# autogen_ext/memory/vector.py

class VectorMemory(Memory):
    def __init__(
        self,
        embedding_model: str = "text-embedding-3-small",
        vector_store: VectorStore | None = None,
        llm_client: ChatCompletionClient | None = None
    ):
        self._embedder = EmbeddingClient(model=embedding_model)
        self._store = vector_store or ChromaVectorStore()
        self._llm = llm_client

    async def add(self, content: str, **kwargs) -> str:
        # Generate embedding
        embedding = await self._embedder.embed(content)

        # Store with vector
        memory_id = str(uuid.uuid4())
        await self._store.upsert(
            id=memory_id,
            embedding=embedding,
            content=content,
            metadata={
                **kwargs.get("metadata", {}),
                "importance": kwargs.get("importance", 0.5),
                "memory_type": kwargs.get("memory_type", "semantic"),
                "created_at": datetime.utcnow().isoformat()
            }
        )
        return memory_id

    async def query(self, query: str, **kwargs) -> list[MemoryItem]:
        # Generate query embedding
        query_embedding = await self._embedder.embed(query)

        # Vector similarity search
        results = await self._store.search(
            embedding=query_embedding,
            top_k=kwargs.get("top_k", 5),
            filter=self._build_filter(kwargs)
        )

        return [
            MemoryItem(
                id=r.id,
                content=r.content,
                metadata=r.metadata,
                importance=r.metadata.get("importance", 0.5),
                memory_type=r.metadata.get("memory_type", "semantic"),
                created_at=datetime.fromisoformat(r.metadata["created_at"]),
                relevance=r.score
            )
            for r in results
        ]

    async def summarize(self, **kwargs) -> str:
        # Get all memories of type
        memories = await self.query(
            "",
            top_k=100,
            memory_type=kwargs.get("memory_type")
        )

        # Use LLM to summarize
        if self._llm:
            prompt = f"Summarize these memories in {kwargs.get('max_tokens', 500)} tokens:\n"
            prompt += "\n".join([m.content for m in memories])

            result = await self._llm.create(
                messages=[UserMessage(content=prompt)]
            )
            return result.content

        # Fallback: concatenate
        return "\n".join([m.content for m in memories])
```

### Automatic Memory Compression

```python
class CompressingMemory(Memory):
    """Memory that automatically compresses old entries."""

    def __init__(
        self,
        base_memory: Memory,
        llm_client: ChatCompletionClient,
        compression_threshold: int = 1000
    ):
        self._base = base_memory
        self._llm = llm_client
        self._threshold = compression_threshold

    async def add(self, content: str, **kwargs) -> str:
        # Add to base memory
        memory_id = await self._base.add(content, **kwargs)

        # Check if compression needed
        count = await self._base.count()
        if count > self._threshold:
            await self._compress()

        return memory_id

    async def _compress(self):
        # Get older, low-importance memories
        old_memories = await self._base.query(
            "",
            top_k=100,
            older_than=datetime.utcnow() - timedelta(hours=24),
            importance_below=0.3
        )

        if len(old_memories) > 10:
            # Summarize them
            summary = await self._base.summarize(memory_ids=[m.id for m in old_memories])

            # Remove old, add summary
            await self._base.forget(memory_ids=[m.id for m in old_memories])
            await self._base.add(
                summary,
                importance=0.5,
                memory_type="semantic",
                metadata={"compressed": True}
            )
```

## Example Usage

### Basic Usage

```python
from autogen_ext.memory import VectorMemory

memory = VectorMemory(
    embedding_model="text-embedding-3-small"
)

# Add memories
await memory.add(
    "The capital of France is Paris",
    memory_type="semantic",
    importance=0.8
)

await memory.add(
    "User asked about travel to France on 2025-01-15",
    memory_type="episodic",
    importance=0.5
)

# Query
results = await memory.query(
    "What do you know about France?",
    top_k=3
)

for item in results:
    print(f"[{item.relevance:.2f}] {item.content}")
```

### With Agent

```python
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.memory import VectorMemory

memory = VectorMemory()

agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    memory=[memory]  # Memory queried before each response
)

# Agent automatically queries and uses memories
result = await agent.run("What do you remember about France?")
```

### Long-Running Agent with Compression

```python
memory = CompressingMemory(
    base_memory=VectorMemory(),
    llm_client=summarization_client,
    compression_threshold=500
)

agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    memory=[memory]
)

# Run many interactions
for task in tasks:
    result = await agent.run(task)
    # Memory automatically compresses older entries
```

## Implementation Plan

### Phase 1: Enhanced Protocol (3 days)
1. Define new Memory protocol
2. Define MemoryItem model
3. Define memory types

### Phase 2: Vector Implementation (5 days)
1. Implement VectorMemory
2. Add embedding client
3. Integrate with Chroma/FAISS

### Phase 3: Advanced Features (5 days)
1. Implement CompressingMemory
2. Add summarization
3. Add forgetting strategies

### Phase 4: Testing & Docs (2 days)
1. Unit tests
2. Integration tests
3. Documentation

**Total Effort:** 15 dev-days

## Backwards Compatibility

- **Extends existing protocol**: Old implementations continue to work
- **Optional features**: Advanced features opt-in
- **Migration helpers**: Helpers to upgrade existing memories

## Alternatives Considered

### 1. External Memory Service

Use dedicated vector DB service.

**Kept as option:** Good for production, but local option needed for development.

### 2. Built-in to Agents

Memory as agent instance variable.

**Rejected because:**
- Less flexible
- Can't share across agents
- Harder to test

## Open Questions

1. **How to handle embedding model changes?**
   - Re-embed all memories?
   - Store multiple embeddings?

2. **Should memories be agent-specific or shared?**
   - Probably configurable
   - Default to isolated

3. **How to handle conflicting memories?**
   - Timestamp-based resolution?
   - Importance-based?

## Success Criteria

- [ ] Vector search working with < 100ms latency
- [ ] Compression reduces memory by 50%
- [ ] RAG retrieval accuracy improved 15%
- [ ] Memory survives agent restart
- [ ] Works with at least 3 vector stores

## References

- [Mem0 Integration](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-ext/src/autogen_ext/memory/mem0.py)
- [Memory Protocol](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/memory/)
- [LangChain Memory Concepts](https://python.langchain.com/docs/modules/memory/)
