"""Tests for the unified structured logging module."""

import json
import logging
from datetime import datetime, timezone
from io import StringIO

import pytest

from autogen_core.logging import (
    AgentEvent,
    BaseEvent,
    ErrorEvent,
    JSONFormatter,
    LogContext,
    ModelEvent,
    StructuredMessageEvent,
    TextFormatter,
    ToolEvent,
    configure_logging,
    get_event_logger,
    get_logger,
)

# Also test backward compatibility with legacy events
from autogen_core.logging import (
    DeliveryStage,
    LLMCallEvent,
    MessageEvent,
    MessageKind,
    ToolCallEvent,
)


class TestBaseEvent:
    """Test BaseEvent class."""

    def test_base_event_creation(self) -> None:
        """Test that BaseEvent can be created with required fields."""
        event = BaseEvent(
            timestamp=datetime.now(timezone.utc),
            event_type="test",
        )
        assert event.event_type == "test"
        assert event.correlation_id is None
        assert event.session_id is None
        assert event.agent_id is None

    def test_base_event_with_correlation(self) -> None:
        """Test that BaseEvent can include correlation context."""
        event = BaseEvent(
            timestamp=datetime.now(timezone.utc),
            event_type="test",
            correlation_id="corr-123",
            session_id="sess-456",
            agent_id="agent/default",
        )
        assert event.correlation_id == "corr-123"
        assert event.session_id == "sess-456"
        assert event.agent_id == "agent/default"

    def test_base_event_str_serialization(self) -> None:
        """Test that BaseEvent serializes to JSON string."""
        event = BaseEvent(
            timestamp=datetime(2025, 11, 19, 10, 30, 0, tzinfo=timezone.utc),
            event_type="test",
        )
        json_str = str(event)
        data = json.loads(json_str)
        assert data["event_type"] == "test"
        assert "timestamp" in data

    def test_base_event_allows_extra_fields(self) -> None:
        """Test that BaseEvent allows extra fields."""
        event = BaseEvent(
            timestamp=datetime.now(timezone.utc),
            event_type="test",
            custom_field="custom_value",  # type: ignore
        )
        data = event.model_dump()
        assert data["custom_field"] == "custom_value"


class TestStructuredMessageEvent:
    """Test StructuredMessageEvent class."""

    def test_message_event_creation(self) -> None:
        """Test creating a message event with factory method."""
        event = StructuredMessageEvent.create(
            sender="sender/default",
            receiver="receiver/default",
            message_type="TextMessage",
            payload_summary="Hello world",
            stage="send",
        )
        assert event.event_type == "message"
        assert event.sender == "sender/default"
        assert event.receiver == "receiver/default"
        assert event.message_type == "TextMessage"
        assert event.stage == "send"
        assert event.timestamp is not None

    def test_message_event_with_correlation(self) -> None:
        """Test message event with correlation context."""
        event = StructuredMessageEvent.create(
            sender="sender/default",
            receiver="receiver/default",
            message_type="TextMessage",
            payload_summary="Hello",
            stage="deliver",
            correlation_id="abc-123",
        )
        assert event.correlation_id == "abc-123"


class TestToolEvent:
    """Test ToolEvent class."""

    def test_tool_event_creation(self) -> None:
        """Test creating a tool event."""
        event = ToolEvent.create(
            tool_name="calculator",
            arguments_summary="2 + 2",
            result_summary="4",
            duration_ms=10.5,
        )
        assert event.event_type == "tool"
        assert event.tool_name == "calculator"
        assert event.duration_ms == 10.5
        assert event.is_error is False

    def test_tool_event_error(self) -> None:
        """Test tool event with error flag."""
        event = ToolEvent.create(
            tool_name="failed_tool",
            arguments_summary="invalid",
            result_summary="Error: Division by zero",
            duration_ms=5.0,
            is_error=True,
        )
        assert event.is_error is True


class TestModelEvent:
    """Test ModelEvent class."""

    def test_model_event_creation(self) -> None:
        """Test creating a model event."""
        event = ModelEvent.create(
            model_name="gpt-4",
            prompt_tokens=100,
            completion_tokens=50,
            duration_ms=1500.0,
            finish_reason="stop",
        )
        assert event.event_type == "model"
        assert event.model_name == "gpt-4"
        assert event.prompt_tokens == 100
        assert event.completion_tokens == 50
        assert event.finish_reason == "stop"


class TestErrorEvent:
    """Test ErrorEvent class."""

    def test_error_event_creation(self) -> None:
        """Test creating an error event."""
        event = ErrorEvent.create(
            error_type="ValueError",
            error_message="Invalid input",
            operation="process_message",
        )
        assert event.event_type == "error"
        assert event.error_type == "ValueError"
        assert event.error_message == "Invalid input"
        assert event.stack_trace is None


class TestAgentEvent:
    """Test AgentEvent class."""

    def test_agent_event_creation(self) -> None:
        """Test creating an agent event."""
        event = AgentEvent.create(
            operation="create",
            agent_type="AssistantAgent",
            agent_id="assistant/default",
        )
        assert event.event_type == "agent"
        assert event.operation == "create"
        assert event.agent_type == "AssistantAgent"


class TestLogContext:
    """Test LogContext class."""

    def test_set_get_correlation_id(self) -> None:
        """Test setting and getting correlation ID."""
        LogContext.set_correlation_id("test-123")
        assert LogContext.get_correlation_id() == "test-123"
        LogContext.clear()

    def test_set_get_session_id(self) -> None:
        """Test setting and getting session ID."""
        LogContext.set_session_id("session-456")
        assert LogContext.get_session_id() == "session-456"
        LogContext.clear()

    def test_correlation_scope(self) -> None:
        """Test correlation scope context manager."""
        LogContext.set_correlation_id("outer")
        assert LogContext.get_correlation_id() == "outer"

        with LogContext.correlation_scope("inner"):
            assert LogContext.get_correlation_id() == "inner"

        assert LogContext.get_correlation_id() == "outer"
        LogContext.clear()

    def test_session_scope(self) -> None:
        """Test session scope context manager."""
        LogContext.set_session_id("outer-session")

        with LogContext.session_scope("inner-session"):
            assert LogContext.get_session_id() == "inner-session"

        assert LogContext.get_session_id() == "outer-session"
        LogContext.clear()

    def test_clear(self) -> None:
        """Test clearing all context."""
        LogContext.set_correlation_id("test")
        LogContext.set_session_id("test")
        LogContext.clear()
        assert LogContext.get_correlation_id() is None
        assert LogContext.get_session_id() is None


class TestJSONFormatter:
    """Test JSONFormatter class."""

    def test_format_base_event(self) -> None:
        """Test formatting a BaseEvent as JSON."""
        formatter = JSONFormatter()

        event = ToolEvent.create(
            tool_name="test_tool",
            arguments_summary="arg1",
            result_summary="result",
            duration_ms=10.0,
        )

        record = logging.LogRecord(
            name="autogen_core.events",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg=event,
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        data = json.loads(output)

        assert data["level"] == "INFO"
        assert data["logger"] == "autogen_core.events"
        assert data["event_type"] == "tool"
        assert data["tool_name"] == "test_tool"
        assert "timestamp" in data

    def test_format_string_message(self) -> None:
        """Test formatting a regular string message."""
        formatter = JSONFormatter()

        record = logging.LogRecord(
            name="autogen_core",
            level=logging.WARNING,
            pathname="",
            lineno=0,
            msg="Test warning message",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)
        data = json.loads(output)

        assert data["level"] == "WARNING"
        assert data["message"] == "Test warning message"


class TestTextFormatter:
    """Test TextFormatter class."""

    def test_format_base_event(self) -> None:
        """Test formatting a BaseEvent as text."""
        formatter = TextFormatter()

        event = ToolEvent.create(
            tool_name="test_tool",
            arguments_summary="arg1",
            result_summary="result",
            duration_ms=10.0,
            correlation_id="corr-123",
        )

        record = logging.LogRecord(
            name="autogen_core.events",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg=event,
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        assert "[tool]" in output
        assert "tool_name=test_tool" in output
        assert "corr=corr-123" in output


class TestConfigureLogging:
    """Test configure_logging function."""

    def test_configure_json_logging(self) -> None:
        """Test configuring JSON logging."""
        # Use a StringIO for testing
        output = StringIO()
        handler = logging.StreamHandler(output)
        handler.setFormatter(JSONFormatter())

        logger = logging.getLogger("autogen_core.test_json")
        logger.setLevel(logging.INFO)
        logger.handlers.clear()
        logger.addHandler(handler)

        event = ToolEvent.create(
            tool_name="test",
            arguments_summary="",
            result_summary="",
            duration_ms=0,
        )
        logger.info(event)

        output.seek(0)
        log_output = output.read()
        data = json.loads(log_output)
        assert data["event_type"] == "tool"

    def test_get_logger(self) -> None:
        """Test get_logger function."""
        logger = get_logger("test_component")
        assert logger.name == "autogen_core.test_component"

        # Test with autogen prefix
        logger2 = get_logger("autogen_agentchat")
        assert logger2.name == "autogen_agentchat"

    def test_get_event_logger(self) -> None:
        """Test get_event_logger function."""
        logger = get_event_logger()
        assert logger.name == "autogen_core.events"


class TestLegacyEventBackwardCompatibility:
    """Test backward compatibility with legacy events."""

    def test_llm_call_event(self) -> None:
        """Test LLMCallEvent still works."""
        event = LLMCallEvent(
            messages=[{"role": "user", "content": "Hello"}],
            response={"content": "Hi there"},
            prompt_tokens=10,
            completion_tokens=5,
        )
        json_str = str(event)
        data = json.loads(json_str)
        assert data["type"] == "LLMCall"
        assert data["prompt_tokens"] == 10

    def test_tool_call_event(self) -> None:
        """Test ToolCallEvent still works."""
        event = ToolCallEvent(
            tool_name="test_tool",
            arguments={"arg": "value"},
            result="success",
        )
        json_str = str(event)
        data = json.loads(json_str)
        assert data["type"] == "ToolCall"
        assert data["tool_name"] == "test_tool"

    def test_message_event(self) -> None:
        """Test MessageEvent still works."""
        from autogen_core import AgentId

        event = MessageEvent(
            payload="test payload",
            sender=AgentId(type="sender", key="default"),
            receiver=AgentId(type="receiver", key="default"),
            kind=MessageKind.DIRECT,
            delivery_stage=DeliveryStage.SEND,
        )
        json_str = str(event)
        data = json.loads(json_str)
        assert data["type"] == "Message"
        assert data["sender"] == "sender/default"


class TestIntegration:
    """Integration tests for structured logging."""

    def test_full_logging_flow(self) -> None:
        """Test a full logging flow with correlation context."""
        output = StringIO()
        handler = logging.StreamHandler(output)
        handler.setFormatter(JSONFormatter())

        logger = logging.getLogger("autogen_core.test_integration")
        logger.setLevel(logging.INFO)
        logger.handlers.clear()
        logger.addHandler(handler)
        logger.propagate = False

        # Set up correlation context
        LogContext.set_correlation_id("flow-123")
        LogContext.set_session_id("session-456")

        # Log a message event
        event = StructuredMessageEvent.create(
            sender="user/default",
            receiver="assistant/default",
            message_type="TextMessage",
            payload_summary="Hello assistant",
            stage="send",
            correlation_id=LogContext.get_correlation_id(),
            session_id=LogContext.get_session_id(),
        )
        logger.info(event)

        output.seek(0)
        log_output = output.read()
        data = json.loads(log_output)

        assert data["correlation_id"] == "flow-123"
        assert data["session_id"] == "session-456"
        assert data["sender"] == "user/default"

        LogContext.clear()

    def test_nested_correlation_scopes(self) -> None:
        """Test nested correlation scopes."""
        LogContext.clear()

        with LogContext.correlation_scope("outer"):
            assert LogContext.get_correlation_id() == "outer"

            with LogContext.correlation_scope("inner"):
                assert LogContext.get_correlation_id() == "inner"

            assert LogContext.get_correlation_id() == "outer"

        assert LogContext.get_correlation_id() is None
