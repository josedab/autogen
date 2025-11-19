# RFC-0002: Unified Structured Logging

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Standardize structured logging across all AutoGen packages with consistent event schemas, correlation IDs, and output formats. This improves observability, debugging, and integration with log aggregation systems.

## Motivation

### Current State

AutoGen uses structured logging in some places but lacks consistency:

```python
# autogen_core/logging.py - Good: Structured events
event_logger.info(MessageEvent(...))

# Various places - Inconsistent: String formatting
logger.info(f"Sending message of type {type(message).__name__}")
```

### Problems

1. **Inconsistent schemas**: Different event structures across packages
2. **No correlation**: Hard to trace message flows across agents
3. **Mixed formats**: Some structured, some string-based
4. **No standard context**: Missing agent_id, session_id, etc.

### Impact

- Difficult to debug multi-agent systems
- Log aggregation systems can't parse consistently
- No end-to-end tracing without OpenTelemetry

## Detailed Design

### Standard Event Schema

Define base event class:

```python
# autogen_core/logging/events.py

from pydantic import BaseModel
from datetime import datetime
from typing import Any

class BaseEvent(BaseModel):
    """Base class for all AutoGen events."""
    timestamp: datetime
    event_type: str
    correlation_id: str | None = None
    session_id: str | None = None
    agent_id: str | None = None

    class Config:
        extra = "allow"  # Allow additional fields

class MessageEvent(BaseEvent):
    event_type: str = "message"
    sender: str | None
    receiver: str | None
    message_type: str
    payload_summary: str  # Truncated for logging
    stage: str  # send, deliver, respond

class ToolEvent(BaseEvent):
    event_type: str = "tool"
    tool_name: str
    arguments_summary: str
    result_summary: str
    duration_ms: float
    is_error: bool = False

class ModelEvent(BaseEvent):
    event_type: str = "model"
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    duration_ms: float
    finish_reason: str
```

### Correlation Context

Propagate correlation through message flow:

```python
# autogen_core/logging/context.py

from contextvars import ContextVar

_correlation_id: ContextVar[str | None] = ContextVar('correlation_id', default=None)
_session_id: ContextVar[str | None] = ContextVar('session_id', default=None)

class LogContext:
    @staticmethod
    def set_correlation_id(id: str):
        _correlation_id.set(id)

    @staticmethod
    def get_correlation_id() -> str | None:
        return _correlation_id.get()

    @staticmethod
    @contextmanager
    def correlation_scope(id: str):
        token = _correlation_id.set(id)
        try:
            yield
        finally:
            _correlation_id.reset(token)
```

### JSON Formatter

Standard JSON output:

```python
# autogen_core/logging/formatters.py

import json
from logging import Formatter, LogRecord

class JSONFormatter(Formatter):
    def format(self, record: LogRecord) -> str:
        if isinstance(record.msg, BaseEvent):
            event = record.msg
            return json.dumps({
                "timestamp": event.timestamp.isoformat(),
                "level": record.levelname,
                "logger": record.name,
                **event.dict()
            })
        else:
            return json.dumps({
                "timestamp": self.formatTime(record),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage()
            })
```

### Logger Configuration

Easy setup:

```python
# autogen_core/logging/config.py

def configure_logging(
    level: str = "INFO",
    format: str = "json",  # or "text"
    output: str = "stderr",  # or file path
):
    """Configure AutoGen logging."""
    handler = logging.StreamHandler() if output == "stderr" else logging.FileHandler(output)

    if format == "json":
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
        ))

    # Configure all AutoGen loggers
    for name in ["autogen_core", "autogen_agentchat", "autogen_ext"]:
        logger = logging.getLogger(name)
        logger.setLevel(level)
        logger.addHandler(handler)
```

### Integration Points

Update existing code to use structured events:

```python
# In SingleThreadedAgentRuntime

async def send_message(self, message, recipient, ...):
    correlation_id = LogContext.get_correlation_id() or str(uuid.uuid4())

    with LogContext.correlation_scope(correlation_id):
        event_logger.info(MessageEvent(
            timestamp=datetime.utcnow(),
            correlation_id=correlation_id,
            sender=str(sender) if sender else None,
            receiver=str(recipient),
            message_type=type(message).__name__,
            payload_summary=self._summarize(message),
            stage="send"
        ))

        # ... existing logic
```

## Example Usage

### Basic Setup

```python
from autogen_core.logging import configure_logging

# Production: JSON to file
configure_logging(
    level="INFO",
    format="json",
    output="/var/log/autogen/events.log"
)

# Development: Text to console
configure_logging(
    level="DEBUG",
    format="text"
)
```

### Log Output

JSON format:
```json
{
  "timestamp": "2025-11-19T10:30:00.000Z",
  "level": "INFO",
  "logger": "autogen_core.events",
  "event_type": "message",
  "correlation_id": "abc-123",
  "sender": "researcher/default",
  "receiver": "analyst/default",
  "message_type": "TextMessage",
  "payload_summary": "Research on quantum...",
  "stage": "send"
}
```

### Querying Logs

With structured logs, easy to query:

```bash
# Find all events for a correlation
jq 'select(.correlation_id == "abc-123")' events.log

# Find all tool executions
jq 'select(.event_type == "tool")' events.log

# Find errors
jq 'select(.is_error == true)' events.log
```

## Implementation Plan

### Phase 1: Core Events (2 days)
1. Define event schemas
2. Implement JSON formatter
3. Add correlation context

### Phase 2: Integration (1 day)
1. Update runtime logging
2. Update model client logging
3. Update tool execution logging

### Phase 3: Documentation (1 day)
1. Usage documentation
2. Migration guide
3. Query examples

**Total Effort:** 4 dev-days

## Backwards Compatibility

- **No breaking changes**: Existing logging continues to work
- **Opt-in configuration**: New format requires explicit configuration
- **Gradual migration**: Can update logging incrementally

## Alternatives Considered

### 1. Use OpenTelemetry Logs

Leverage OTel logging signal.

**Rejected because:**
- OTel logging not as mature as traces
- Adds dependency for simple logging
- Can add later as option

### 2. Custom Event System

Build separate event bus.

**Rejected because:**
- Reinventing the wheel
- Python logging is well-understood
- Would require new learning

## Open Questions

1. **Should events be emitted to both logger and OTel?**
   - Could duplicate information
   - Might be useful for different consumers

2. **How to handle sensitive data in logs?**
   - Currently truncate payloads
   - Could add PII scrubbing

3. **Should we support log levels per event type?**
   - Model events at DEBUG, errors at ERROR
   - Adds complexity

## Success Criteria

- [ ] All packages use structured events
- [ ] Correlation IDs propagate through message flow
- [ ] JSON output parseable by common tools
- [ ] Documentation with query examples
- [ ] No performance regression (< 1ms per event)

## References

- [Structured Logging in Python](https://www.structlog.org/)
- Current logging: [`logging.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/logging.py)
