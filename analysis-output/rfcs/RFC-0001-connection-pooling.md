# RFC-0001: Connection Pooling for Model Clients

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Add connection pooling support to model clients to reduce latency and improve throughput for repeated LLM calls. Currently, each request may establish a new connection, adding unnecessary overhead.

## Motivation

### Problem

The current model client implementations (particularly OpenAI and Azure) create new HTTP connections for each request. In production scenarios with multiple sequential calls, this adds significant latency:

```python
# Current: Each call potentially opens new connection
for task in tasks:
    result = await client.create(messages=[...])  # ~50ms connection overhead
```

### Impact

- **Latency**: 50-100ms overhead per request for connection establishment
- **Resource usage**: Excessive socket churn
- **Rate limiting**: Harder to manage connection-level limits

### User Requests

This is a common optimization request from users building production systems with high call volumes.

## Detailed Design

### Changes to ChatCompletionClient

Add optional connection pooling configuration:

```python
# In autogen_ext/models/openai/_openai_client.py

class OpenAIChatCompletionClient:
    def __init__(
        self,
        model: str,
        *,
        api_key: str | None = None,
        # New parameters
        max_connections: int = 10,
        keepalive_timeout: float = 30.0,
        connection_timeout: float = 5.0,
        **kwargs
    ):
        # Create pooled HTTP client
        limits = httpx.Limits(
            max_keepalive_connections=max_connections,
            max_connections=max_connections * 2,
            keepalive_expiry=keepalive_timeout
        )
        timeout = httpx.Timeout(
            connect=connection_timeout,
            read=60.0,
            write=60.0
        )
        self._http_client = httpx.AsyncClient(
            limits=limits,
            timeout=timeout
        )
```

### Connection Lifecycle

```python
class OpenAIChatCompletionClient:
    async def create(self, messages, **kwargs):
        # Reuse pooled connection
        response = await self._http_client.post(
            self._endpoint,
            json=payload,
            headers=self._headers
        )
        return self._parse_response(response)

    async def close(self):
        """Close the connection pool."""
        await self._http_client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()
```

### Configuration Schema

Add to component configuration:

```python
class OpenAIClientConfig(BaseModel):
    model: str
    api_key: str | None = None
    max_connections: int = Field(default=10, ge=1, le=100)
    keepalive_timeout: float = Field(default=30.0, ge=1.0)
    connection_timeout: float = Field(default=5.0, ge=1.0)
```

### Backward Compatibility

- Default behavior unchanged (pool size of 10)
- Existing code continues to work
- New parameters are optional

## Example Usage

### Before

```python
client = OpenAIChatCompletionClient(model="gpt-4o")

# Each call may open new connection
for i in range(100):
    result = await client.create(messages=[...])
```

### After

```python
# Explicit pool configuration
async with OpenAIChatCompletionClient(
    model="gpt-4o",
    max_connections=20,
    keepalive_timeout=60.0
) as client:
    # Connections reused automatically
    for i in range(100):
        result = await client.create(messages=[...])
```

## Implementation Plan

### Phase 1: Core Implementation (2 days)
1. Update `OpenAIChatCompletionClient` with httpx pooling
2. Add configuration parameters
3. Implement `close()` and context manager

### Phase 2: Other Clients (1 day)
1. Apply same pattern to `AzureOpenAIChatCompletionClient`
2. Apply to `AnthropicChatCompletionClient`

### Phase 3: Testing & Documentation (1 day)
1. Unit tests for pool behavior
2. Integration tests for connection reuse
3. Update documentation

**Total Effort:** 4 dev-days

## Backwards Compatibility

- **No breaking changes**: All existing code continues to work
- **Default pooling**: Pooling enabled by default with sensible defaults
- **Graceful degradation**: If pooling fails, falls back to single connections

## Alternatives Considered

### 1. Global Connection Pool

Share a pool across all clients.

**Rejected because:**
- Harder to configure per-client
- Resource contention between different models
- Less predictable behavior

### 2. External HTTP Client Injection

Allow users to inject their own httpx client.

**Considered for future:** Good for advanced users, but adds complexity. Can be added later as enhancement.

### 3. Connection Pool Manager

Separate manager class for pools.

**Rejected because:**
- Over-engineering for this use case
- Adds indirection without clear benefit

## Open Questions

1. **Should we add metrics for pool utilization?**
   - Useful for monitoring
   - Can be added in follow-up RFC

2. **Should pool settings be runtime-configurable?**
   - Currently design-time only
   - Runtime changes would require reconnection

3. **How to handle pool exhaustion?**
   - Current: Block and wait
   - Alternative: Fail fast with clear error

## Success Criteria

- [ ] P95 latency reduced by 20% for sequential calls
- [ ] No increase in memory usage per client
- [ ] All existing tests pass
- [ ] New tests for pool behavior
- [ ] Documentation updated

## References

- [httpx Connection Pooling](https://www.python-httpx.org/advanced/#pool-limit-configuration)
- Current implementation: [`_openai_client.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-ext/src/autogen_ext/models/openai/_openai_client.py)
