# RFC-0004: Unified Error Handling Framework

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Introduce a comprehensive error handling framework with a structured exception hierarchy, error codes, and recovery patterns. This improves debugging experience and enables programmatic error handling.

## Motivation

### Current State

AutoGen has limited exception types:

```python
# Current exceptions (from autogen_core/exceptions.py)
class CantHandleException(Exception): pass
class MessageDroppedException(Exception): pass
```

Most errors are generic `ValueError`, `RuntimeError`, or `Exception` with string messages.

### Problems

1. **No error codes**: Can't programmatically handle specific errors
2. **Inconsistent messages**: Different formats across packages
3. **No context**: Errors don't include relevant state
4. **Hard to debug**: Stack traces don't show agent context
5. **No recovery guidance**: Errors don't suggest fixes

### User Impact

```python
try:
    result = await agent.run(task)
except Exception as e:
    # What kind of error? What can I do?
    # Is it retryable? What caused it?
    print(e)  # "Error processing message"
```

## Detailed Design

### Exception Hierarchy

```python
# autogen_core/exceptions.py

class AutoGenError(Exception):
    """Base exception for all AutoGen errors."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str,
        context: dict | None = None,
        cause: Exception | None = None,
        recoverable: bool = False,
        suggestion: str | None = None
    ):
        super().__init__(message)
        self.error_code = error_code
        self.context = context or {}
        self.cause = cause
        self.recoverable = recoverable
        self.suggestion = suggestion

    def to_dict(self) -> dict:
        return {
            "error_code": self.error_code,
            "message": str(self),
            "context": self.context,
            "recoverable": self.recoverable,
            "suggestion": self.suggestion
        }

# Agent errors
class AgentError(AutoGenError):
    """Agent-related errors."""
    pass

class AgentNotFoundError(AgentError):
    """Agent type not registered."""
    def __init__(self, agent_type: str, **kwargs):
        super().__init__(
            f"Agent type '{agent_type}' not found",
            error_code="AGENT_NOT_FOUND",
            context={"agent_type": agent_type},
            suggestion="Register the agent with runtime.register_factory()",
            **kwargs
        )

class HandlerNotFoundError(AgentError):
    """No handler for message type."""
    def __init__(self, agent_id: str, message_type: str, **kwargs):
        super().__init__(
            f"No handler for {message_type} in {agent_id}",
            error_code="HANDLER_NOT_FOUND",
            context={"agent_id": agent_id, "message_type": message_type},
            suggestion="Add a @message_handler for this type",
            **kwargs
        )

# Model errors
class ModelError(AutoGenError):
    """Model client errors."""
    pass

class RateLimitError(ModelError):
    """API rate limit exceeded."""
    def __init__(self, retry_after: float | None = None, **kwargs):
        super().__init__(
            "Rate limit exceeded",
            error_code="RATE_LIMIT",
            context={"retry_after": retry_after},
            recoverable=True,
            suggestion=f"Retry after {retry_after}s" if retry_after else "Implement exponential backoff",
            **kwargs
        )

class ContextLengthError(ModelError):
    """Context too long for model."""
    def __init__(self, tokens: int, limit: int, **kwargs):
        super().__init__(
            f"Context length {tokens} exceeds limit {limit}",
            error_code="CONTEXT_TOO_LONG",
            context={"tokens": tokens, "limit": limit},
            suggestion="Use TokenLimitedChatCompletionContext or reduce history",
            **kwargs
        )

# Tool errors
class ToolError(AutoGenError):
    """Tool execution errors."""
    pass

class ToolNotFoundError(ToolError):
    """Tool not registered."""
    pass

class ToolExecutionError(ToolError):
    """Tool execution failed."""
    def __init__(self, tool_name: str, cause: Exception, **kwargs):
        super().__init__(
            f"Tool '{tool_name}' failed: {cause}",
            error_code="TOOL_EXECUTION_FAILED",
            context={"tool_name": tool_name},
            cause=cause,
            recoverable=True,
            suggestion="Check tool implementation and inputs",
            **kwargs
        )

# Runtime errors
class RuntimeError(AutoGenError):
    """Runtime errors."""
    pass

class MessageDroppedError(RuntimeError):
    """Message was dropped."""
    pass

class QueueFullError(RuntimeError):
    """Message queue is full."""
    pass
```

### Error Codes

Standard codes for programmatic handling:

```python
# autogen_core/exceptions.py

class ErrorCode:
    # Agent errors (1xxx)
    AGENT_NOT_FOUND = "AGENT_1001"
    HANDLER_NOT_FOUND = "AGENT_1002"
    AGENT_INIT_FAILED = "AGENT_1003"

    # Model errors (2xxx)
    RATE_LIMIT = "MODEL_2001"
    CONTEXT_TOO_LONG = "MODEL_2002"
    INVALID_RESPONSE = "MODEL_2003"
    AUTH_FAILED = "MODEL_2004"

    # Tool errors (3xxx)
    TOOL_NOT_FOUND = "TOOL_3001"
    TOOL_EXECUTION_FAILED = "TOOL_3002"
    TOOL_TIMEOUT = "TOOL_3003"

    # Runtime errors (4xxx)
    MESSAGE_DROPPED = "RUNTIME_4001"
    QUEUE_FULL = "RUNTIME_4002"
    SUBSCRIPTION_FAILED = "RUNTIME_4003"
```

### Error Handler

Centralized error handling:

```python
# autogen_core/error_handler.py

class ErrorHandler:
    def __init__(self):
        self._handlers: dict[str, Callable] = {}

    def register(self, error_code: str, handler: Callable):
        self._handlers[error_code] = handler

    async def handle(self, error: AutoGenError) -> Any:
        if error.error_code in self._handlers:
            return await self._handlers[error.error_code](error)
        raise error

# Usage
error_handler = ErrorHandler()

@error_handler.register(ErrorCode.RATE_LIMIT)
async def handle_rate_limit(error: RateLimitError):
    retry_after = error.context.get("retry_after", 60)
    await asyncio.sleep(retry_after)
    return "retry"
```

## Example Usage

### Catching Specific Errors

```python
from autogen_core.exceptions import (
    AutoGenError,
    RateLimitError,
    ContextLengthError
)

try:
    result = await agent.run(task)
except RateLimitError as e:
    print(f"Rate limited. {e.suggestion}")
    await asyncio.sleep(e.context["retry_after"])
    # Retry...
except ContextLengthError as e:
    print(f"Context too long: {e.context['tokens']} > {e.context['limit']}")
    # Truncate and retry...
except AutoGenError as e:
    # Any AutoGen error
    print(f"Error [{e.error_code}]: {e}")
    if e.recoverable:
        # Attempt recovery
        pass
```

### Error Logging

```python
try:
    result = await agent.run(task)
except AutoGenError as e:
    logger.error(
        "Agent error",
        extra=e.to_dict()
    )
```

## Implementation Plan

### Phase 1: Exception Hierarchy (4 days)
1. Define base exception class
2. Implement agent errors
3. Implement model errors
4. Implement tool/runtime errors

### Phase 2: Integration (4 days)
1. Update runtime to raise new exceptions
2. Update model clients
3. Update tool execution
4. Update agents

### Phase 3: Documentation (2 days)
1. Error code reference
2. Handling examples
3. Recovery patterns

**Total Effort:** 10 dev-days

## Backwards Compatibility

- **Some breaking changes**: Existing catches may need updates
- **Migration path**: Old exceptions subclass new ones initially
- **Deprecation period**: Old exceptions work for 2 releases

```python
# Compatibility shim
class CantHandleException(HandlerNotFoundError):
    """Deprecated: Use HandlerNotFoundError"""
    pass
```

## Alternatives Considered

### 1. Result Types

Return `Result[T, E]` instead of raising.

**Rejected because:**
- Major API change
- Not Pythonic
- Type hints more complex

### 2. Error Dictionary

Return error info in dict.

**Rejected because:**
- Less type-safe
- Easy to ignore
- Can't use with try/except

## Open Questions

1. **Should errors include stack traces?**
   - Useful for debugging
   - But increases memory usage

2. **Should we add error telemetry?**
   - Auto-report errors
   - Privacy considerations

3. **How verbose should error messages be?**
   - Detailed helps debugging
   - But can be overwhelming

## Success Criteria

- [ ] All errors have error codes
- [ ] All errors include context
- [ ] Recoverable errors marked
- [ ] Suggestions for common errors
- [ ] 40% reduction in debugging time

## References

- [PEP 3134 - Exception Chaining](https://peps.python.org/pep-3134/)
- Current exceptions: [`exceptions.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/exceptions.py)
