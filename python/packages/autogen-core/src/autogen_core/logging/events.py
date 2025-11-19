"""Structured event schemas for AutoGen logging.

This module defines Pydantic-based event classes for consistent structured logging
across all AutoGen packages.
"""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict


class BaseEvent(BaseModel):
    """Base class for all AutoGen structured events.

    All events include standard fields for correlation and tracing:
    - timestamp: When the event occurred
    - event_type: Type identifier for the event
    - correlation_id: ID to correlate related events across a message flow
    - session_id: ID for the overall session
    - agent_id: ID of the agent involved in the event
    """

    timestamp: datetime
    event_type: str
    correlation_id: str | None = None
    session_id: str | None = None
    agent_id: str | None = None

    model_config = ConfigDict(extra="allow")

    def __str__(self) -> str:
        """Return JSON representation for logging."""
        import json

        data = self.model_dump(mode="json")
        # Convert datetime to ISO format string
        if isinstance(data.get("timestamp"), str):
            pass  # Already serialized
        elif data.get("timestamp"):
            data["timestamp"] = data["timestamp"]
        return json.dumps(data)


class StructuredMessageEvent(BaseEvent):
    """Event for message operations in the runtime.

    Tracks messages as they flow through the system, including
    send, deliver, and respond stages.
    """

    event_type: str = "message"
    sender: str | None = None
    receiver: str | None = None
    message_type: str = ""
    payload_summary: str = ""
    stage: str = ""  # send, deliver, respond

    @classmethod
    def create(
        cls,
        sender: str | None,
        receiver: str | None,
        message_type: str,
        payload_summary: str,
        stage: str,
        correlation_id: str | None = None,
        session_id: str | None = None,
        agent_id: str | None = None,
    ) -> "StructuredMessageEvent":
        """Factory method to create a message event with current timestamp."""
        return cls(
            timestamp=datetime.now(timezone.utc),
            sender=sender,
            receiver=receiver,
            message_type=message_type,
            payload_summary=payload_summary,
            stage=stage,
            correlation_id=correlation_id,
            session_id=session_id,
            agent_id=agent_id,
        )


class ToolEvent(BaseEvent):
    """Event for tool executions.

    Tracks tool calls with arguments, results, and timing information.
    """

    event_type: str = "tool"
    tool_name: str = ""
    arguments_summary: str = ""
    result_summary: str = ""
    duration_ms: float = 0.0
    is_error: bool = False

    @classmethod
    def create(
        cls,
        tool_name: str,
        arguments_summary: str,
        result_summary: str,
        duration_ms: float,
        is_error: bool = False,
        correlation_id: str | None = None,
        session_id: str | None = None,
        agent_id: str | None = None,
    ) -> "ToolEvent":
        """Factory method to create a tool event with current timestamp."""
        return cls(
            timestamp=datetime.now(timezone.utc),
            tool_name=tool_name,
            arguments_summary=arguments_summary,
            result_summary=result_summary,
            duration_ms=duration_ms,
            is_error=is_error,
            correlation_id=correlation_id,
            session_id=session_id,
            agent_id=agent_id,
        )


class ModelEvent(BaseEvent):
    """Event for model/LLM calls.

    Tracks LLM invocations with token usage and timing information.
    """

    event_type: str = "model"
    model_name: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_ms: float = 0.0
    finish_reason: str = ""

    @classmethod
    def create(
        cls,
        model_name: str,
        prompt_tokens: int,
        completion_tokens: int,
        duration_ms: float,
        finish_reason: str = "",
        correlation_id: str | None = None,
        session_id: str | None = None,
        agent_id: str | None = None,
    ) -> "ModelEvent":
        """Factory method to create a model event with current timestamp."""
        return cls(
            timestamp=datetime.now(timezone.utc),
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_ms=duration_ms,
            finish_reason=finish_reason,
            correlation_id=correlation_id,
            session_id=session_id,
            agent_id=agent_id,
        )


class ErrorEvent(BaseEvent):
    """Event for errors and exceptions.

    Tracks errors with context about what operation failed.
    """

    event_type: str = "error"
    error_type: str = ""
    error_message: str = ""
    operation: str = ""
    stack_trace: str | None = None

    @classmethod
    def create(
        cls,
        error_type: str,
        error_message: str,
        operation: str,
        stack_trace: str | None = None,
        correlation_id: str | None = None,
        session_id: str | None = None,
        agent_id: str | None = None,
    ) -> "ErrorEvent":
        """Factory method to create an error event with current timestamp."""
        return cls(
            timestamp=datetime.now(timezone.utc),
            error_type=error_type,
            error_message=error_message,
            operation=operation,
            stack_trace=stack_trace,
            correlation_id=correlation_id,
            session_id=session_id,
            agent_id=agent_id,
        )


class AgentEvent(BaseEvent):
    """Event for agent lifecycle operations.

    Tracks agent creation, destruction, and state changes.
    """

    event_type: str = "agent"
    operation: str = ""  # create, destroy, state_change
    agent_type: str = ""
    details: dict[str, Any] | None = None

    @classmethod
    def create(
        cls,
        operation: str,
        agent_type: str,
        agent_id: str | None = None,
        details: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        session_id: str | None = None,
    ) -> "AgentEvent":
        """Factory method to create an agent event with current timestamp."""
        return cls(
            timestamp=datetime.now(timezone.utc),
            operation=operation,
            agent_type=agent_type,
            agent_id=agent_id,
            details=details,
            correlation_id=correlation_id,
            session_id=session_id,
        )
