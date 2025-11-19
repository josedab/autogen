"""Unified structured logging for AutoGen.

This module provides consistent structured logging across all AutoGen packages
with standard event schemas, correlation IDs, and output formats.

Structured Events:
    - BaseEvent: Base class for all events
    - StructuredMessageEvent: Message flow events
    - ToolEvent: Tool execution events
    - ModelEvent: LLM call events
    - ErrorEvent: Error/exception events
    - AgentEvent: Agent lifecycle events

Context Management:
    - LogContext: Correlation and session ID management

Configuration:
    - configure_logging: Easy setup for all AutoGen loggers
    - get_logger: Get a namespaced logger
    - get_event_logger: Get the event logger

Legacy Events (backward compatible):
    - LLMCallEvent, LLMStreamStartEvent, LLMStreamEndEvent
    - ToolCallEvent
    - MessageEvent, MessageDroppedEvent
    - MessageHandlerExceptionEvent, AgentConstructionExceptionEvent
    - MessageKind, DeliveryStage

Example:
    >>> from autogen_core.logging import configure_logging, get_event_logger, ToolEvent
    >>>
    >>> # Configure structured JSON logging
    >>> configure_logging(level="INFO", format="json")
    >>>
    >>> # Log a structured event
    >>> logger = get_event_logger()
    >>> logger.info(ToolEvent.create(
    ...     tool_name="calculator",
    ...     arguments_summary="2 + 2",
    ...     result_summary="4",
    ...     duration_ms=10.5
    ... ))
"""

# New structured logging components
from .config import configure_logging, get_event_logger, get_logger
from .context import LogContext
from .events import (
    AgentEvent,
    BaseEvent,
    ErrorEvent,
    ModelEvent,
    StructuredMessageEvent,
    ToolEvent,
)
from .formatters import JSONFormatter, TextFormatter

# Legacy events for backward compatibility
# Import from the old module location and re-export
from ._legacy import (
    AgentConstructionExceptionEvent,
    DeliveryStage,
    LLMCallEvent,
    LLMStreamEndEvent,
    LLMStreamStartEvent,
    MessageDroppedEvent,
    MessageEvent,
    MessageHandlerExceptionEvent,
    MessageKind,
    ToolCallEvent,
)

__all__ = [
    # New structured logging
    "BaseEvent",
    "StructuredMessageEvent",
    "ToolEvent",
    "ModelEvent",
    "ErrorEvent",
    "AgentEvent",
    "LogContext",
    "JSONFormatter",
    "TextFormatter",
    "configure_logging",
    "get_logger",
    "get_event_logger",
    # Legacy events (backward compatible)
    "LLMCallEvent",
    "LLMStreamStartEvent",
    "LLMStreamEndEvent",
    "ToolCallEvent",
    "MessageEvent",
    "MessageDroppedEvent",
    "MessageHandlerExceptionEvent",
    "AgentConstructionExceptionEvent",
    "MessageKind",
    "DeliveryStage",
]
