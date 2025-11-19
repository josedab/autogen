"""
Tests for the unified error handling framework.

RFC Reference: RFC-0004 - Unified Error Handling Framework
"""

import pytest

from autogen_core import (
    AgentError,
    AgentInitializationError,
    AgentNotFoundError,
    AutoGenError,
    AutoGenRuntimeError,
    CantHandleException,
    ContextLengthError,
    ErrorCode,
    ErrorHandler,
    HandlerNotFoundError,
    InvalidModelResponseError,
    MessageDroppedError,
    MessageDroppedException,
    ModelAuthenticationError,
    ModelError,
    NotAccessibleError,
    QueueFullError,
    RateLimitError,
    SubscriptionError,
    ToolError,
    ToolExecutionError,
    ToolNotFoundError,
    ToolTimeoutError,
    UndeliverableException,
    error_handler,
)


class TestAutoGenError:
    """Tests for the base AutoGenError class."""

    def test_basic_creation(self) -> None:
        """Test creating a basic AutoGenError."""
        error = AutoGenError(
            "Test error message",
            error_code="TEST_001",
        )
        assert str(error) == "Test error message"
        assert error.error_code == "TEST_001"
        assert error.context == {}
        assert error.cause is None
        assert error.recoverable is False
        assert error.suggestion is None

    def test_full_creation(self) -> None:
        """Test creating an AutoGenError with all parameters."""
        cause = ValueError("Original error")
        error = AutoGenError(
            "Test error message",
            error_code="TEST_001",
            context={"key": "value"},
            cause=cause,
            recoverable=True,
            suggestion="Try again",
        )
        assert str(error) == "Test error message"
        assert error.error_code == "TEST_001"
        assert error.context == {"key": "value"}
        assert error.cause is cause
        assert error.recoverable is True
        assert error.suggestion == "Try again"

    def test_to_dict(self) -> None:
        """Test converting error to dictionary."""
        error = AutoGenError(
            "Test error",
            error_code="TEST_001",
            context={"key": "value"},
            recoverable=True,
            suggestion="Fix it",
        )
        result = error.to_dict()
        assert result == {
            "error_code": "TEST_001",
            "message": "Test error",
            "context": {"key": "value"},
            "recoverable": True,
            "suggestion": "Fix it",
        }

    def test_repr(self) -> None:
        """Test error repr."""
        error = AutoGenError(
            "Test error",
            error_code="TEST_001",
            recoverable=True,
        )
        repr_str = repr(error)
        assert "AutoGenError" in repr_str
        assert "TEST_001" in repr_str
        assert "Test error" in repr_str

    def test_exception_inheritance(self) -> None:
        """Test that AutoGenError inherits from Exception."""
        error = AutoGenError("Test", error_code="TEST")
        assert isinstance(error, Exception)

    def test_raise_and_catch(self) -> None:
        """Test raising and catching AutoGenError."""
        with pytest.raises(AutoGenError) as exc_info:
            raise AutoGenError("Test error", error_code="TEST")
        assert exc_info.value.error_code == "TEST"


class TestErrorCode:
    """Tests for the ErrorCode class."""

    def test_agent_error_codes(self) -> None:
        """Test agent error codes exist and have correct format."""
        assert ErrorCode.AGENT_NOT_FOUND == "AGENT_1001"
        assert ErrorCode.HANDLER_NOT_FOUND == "AGENT_1002"
        assert ErrorCode.AGENT_INIT_FAILED == "AGENT_1003"

    def test_model_error_codes(self) -> None:
        """Test model error codes exist and have correct format."""
        assert ErrorCode.RATE_LIMIT == "MODEL_2001"
        assert ErrorCode.CONTEXT_TOO_LONG == "MODEL_2002"
        assert ErrorCode.INVALID_RESPONSE == "MODEL_2003"
        assert ErrorCode.AUTH_FAILED == "MODEL_2004"

    def test_tool_error_codes(self) -> None:
        """Test tool error codes exist and have correct format."""
        assert ErrorCode.TOOL_NOT_FOUND == "TOOL_3001"
        assert ErrorCode.TOOL_EXECUTION_FAILED == "TOOL_3002"
        assert ErrorCode.TOOL_TIMEOUT == "TOOL_3003"

    def test_runtime_error_codes(self) -> None:
        """Test runtime error codes exist and have correct format."""
        assert ErrorCode.MESSAGE_DROPPED == "RUNTIME_4001"
        assert ErrorCode.QUEUE_FULL == "RUNTIME_4002"
        assert ErrorCode.SUBSCRIPTION_FAILED == "RUNTIME_4003"


class TestAgentErrors:
    """Tests for agent-related exceptions."""

    def test_agent_error_inheritance(self) -> None:
        """Test AgentError inherits from AutoGenError."""
        error = AgentNotFoundError("test_agent")
        assert isinstance(error, AgentError)
        assert isinstance(error, AutoGenError)

    def test_agent_not_found_error(self) -> None:
        """Test AgentNotFoundError creation."""
        error = AgentNotFoundError("my_agent")
        assert "my_agent" in str(error)
        assert error.error_code == ErrorCode.AGENT_NOT_FOUND
        assert error.context["agent_type"] == "my_agent"
        assert error.suggestion is not None

    def test_handler_not_found_error(self) -> None:
        """Test HandlerNotFoundError creation."""
        error = HandlerNotFoundError("agent_1", "MyMessage")
        assert "MyMessage" in str(error)
        assert "agent_1" in str(error)
        assert error.error_code == ErrorCode.HANDLER_NOT_FOUND
        assert error.context["agent_id"] == "agent_1"
        assert error.context["message_type"] == "MyMessage"

    def test_agent_initialization_error(self) -> None:
        """Test AgentInitializationError creation."""
        cause = ValueError("Init failed")
        error = AgentInitializationError("my_agent", cause)
        assert "my_agent" in str(error)
        assert error.error_code == ErrorCode.AGENT_INIT_FAILED
        assert error.cause is cause
        assert error.context["agent_type"] == "my_agent"


class TestModelErrors:
    """Tests for model-related exceptions."""

    def test_model_error_inheritance(self) -> None:
        """Test ModelError inherits from AutoGenError."""
        error = RateLimitError()
        assert isinstance(error, ModelError)
        assert isinstance(error, AutoGenError)

    def test_rate_limit_error_default(self) -> None:
        """Test RateLimitError with default values."""
        error = RateLimitError()
        assert error.error_code == ErrorCode.RATE_LIMIT
        assert error.recoverable is True
        assert error.context["retry_after"] is None
        assert "backoff" in error.suggestion.lower()

    def test_rate_limit_error_with_retry(self) -> None:
        """Test RateLimitError with retry_after."""
        error = RateLimitError(retry_after=30.0)
        assert error.context["retry_after"] == 30.0
        assert "30" in error.suggestion

    def test_context_length_error(self) -> None:
        """Test ContextLengthError creation."""
        error = ContextLengthError(tokens=10000, limit=8000)
        assert "10000" in str(error)
        assert "8000" in str(error)
        assert error.error_code == ErrorCode.CONTEXT_TOO_LONG
        assert error.context["tokens"] == 10000
        assert error.context["limit"] == 8000

    def test_invalid_model_response_error(self) -> None:
        """Test InvalidModelResponseError creation."""
        error = InvalidModelResponseError("Invalid JSON", response={"bad": "data"})
        assert "Invalid JSON" in str(error)
        assert error.error_code == ErrorCode.INVALID_RESPONSE
        assert error.recoverable is True
        assert "bad" in error.context["response"]

    def test_model_authentication_error(self) -> None:
        """Test ModelAuthenticationError creation."""
        error = ModelAuthenticationError("openai")
        assert "openai" in str(error)
        assert error.error_code == ErrorCode.AUTH_FAILED
        assert error.context["provider"] == "openai"


class TestToolErrors:
    """Tests for tool-related exceptions."""

    def test_tool_error_inheritance(self) -> None:
        """Test ToolError inherits from AutoGenError."""
        error = ToolNotFoundError("my_tool")
        assert isinstance(error, ToolError)
        assert isinstance(error, AutoGenError)

    def test_tool_not_found_error(self) -> None:
        """Test ToolNotFoundError creation."""
        error = ToolNotFoundError("calculator")
        assert "calculator" in str(error)
        assert error.error_code == ErrorCode.TOOL_NOT_FOUND
        assert error.context["tool_name"] == "calculator"

    def test_tool_execution_error(self) -> None:
        """Test ToolExecutionError creation."""
        cause = RuntimeError("Division by zero")
        error = ToolExecutionError("calculator", cause)
        assert "calculator" in str(error)
        assert "Division by zero" in str(error)
        assert error.error_code == ErrorCode.TOOL_EXECUTION_FAILED
        assert error.cause is cause
        assert error.recoverable is True

    def test_tool_timeout_error(self) -> None:
        """Test ToolTimeoutError creation."""
        error = ToolTimeoutError("slow_tool", timeout=30.0)
        assert "slow_tool" in str(error)
        assert "30" in str(error)
        assert error.error_code == ErrorCode.TOOL_TIMEOUT
        assert error.context["timeout"] == 30.0
        assert error.recoverable is True


class TestRuntimeErrors:
    """Tests for runtime-related exceptions."""

    def test_runtime_error_inheritance(self) -> None:
        """Test AutoGenRuntimeError inherits from AutoGenError."""
        error = MessageDroppedError()
        assert isinstance(error, AutoGenRuntimeError)
        assert isinstance(error, AutoGenError)

    def test_message_dropped_error(self) -> None:
        """Test MessageDroppedError creation."""
        error = MessageDroppedError("Queue overflow")
        assert "Queue overflow" in str(error)
        assert error.error_code == ErrorCode.MESSAGE_DROPPED
        assert error.context["reason"] == "Queue overflow"

    def test_queue_full_error(self) -> None:
        """Test QueueFullError creation."""
        error = QueueFullError("main_queue", max_size=100)
        assert "main_queue" in str(error)
        assert error.error_code == ErrorCode.QUEUE_FULL
        assert error.context["queue_name"] == "main_queue"
        assert error.context["max_size"] == 100
        assert error.recoverable is True

    def test_subscription_error(self) -> None:
        """Test SubscriptionError creation."""
        error = SubscriptionError("Failed to subscribe", topic="events")
        assert "Failed to subscribe" in str(error)
        assert error.error_code == ErrorCode.SUBSCRIPTION_FAILED
        assert error.context["topic"] == "events"


class TestLegacyExceptions:
    """Tests for backwards-compatible legacy exceptions."""

    def test_cant_handle_exception(self) -> None:
        """Test CantHandleException backwards compatibility."""
        error = CantHandleException("Custom message")
        assert isinstance(error, HandlerNotFoundError)
        assert isinstance(error, AgentError)
        assert isinstance(error, AutoGenError)
        assert "Custom message" in str(error)

    def test_undeliverable_exception(self) -> None:
        """Test UndeliverableException backwards compatibility."""
        error = UndeliverableException("Cannot deliver")
        assert isinstance(error, AutoGenRuntimeError)
        assert isinstance(error, AutoGenError)
        assert "Cannot deliver" in str(error)

    def test_message_dropped_exception(self) -> None:
        """Test MessageDroppedException backwards compatibility."""
        error = MessageDroppedException("Dropped")
        assert isinstance(error, MessageDroppedError)
        assert isinstance(error, AutoGenRuntimeError)
        assert isinstance(error, AutoGenError)

    def test_not_accessible_error(self) -> None:
        """Test NotAccessibleError backwards compatibility."""
        error = NotAccessibleError("Remote value")
        assert isinstance(error, AutoGenRuntimeError)
        assert isinstance(error, AutoGenError)
        assert "Remote value" in str(error)


class TestErrorHandler:
    """Tests for the ErrorHandler class."""

    @pytest.mark.asyncio
    async def test_register_and_handle(self) -> None:
        """Test registering and handling errors."""
        handler = ErrorHandler()

        @handler.register("TEST_001")
        async def handle_test(error: AutoGenError) -> str:
            return f"handled: {error.error_code}"

        error = AutoGenError("Test", error_code="TEST_001")
        result = await handler.handle(error)
        assert result == "handled: TEST_001"

    @pytest.mark.asyncio
    async def test_register_handler_method(self) -> None:
        """Test register_handler method."""
        handler = ErrorHandler()

        async def my_handler(error: AutoGenError) -> str:
            return "success"

        handler.register_handler("TEST_002", my_handler)
        error = AutoGenError("Test", error_code="TEST_002")
        result = await handler.handle(error)
        assert result == "success"

    @pytest.mark.asyncio
    async def test_handle_unregistered_error(self) -> None:
        """Test handling unregistered error raises."""
        handler = ErrorHandler()
        error = AutoGenError("Test", error_code="UNREGISTERED")

        with pytest.raises(AutoGenError) as exc_info:
            await handler.handle(error)
        assert exc_info.value is error

    @pytest.mark.asyncio
    async def test_try_handle_success(self) -> None:
        """Test try_handle with registered handler."""
        handler = ErrorHandler()

        @handler.register("TEST_003")
        async def handle_test(error: AutoGenError) -> str:
            return "result"

        error = AutoGenError("Test", error_code="TEST_003")
        handled, result = await handler.try_handle(error)
        assert handled is True
        assert result == "result"

    @pytest.mark.asyncio
    async def test_try_handle_not_registered(self) -> None:
        """Test try_handle with unregistered error."""
        handler = ErrorHandler()
        error = AutoGenError("Test", error_code="UNREGISTERED")

        handled, result = await handler.try_handle(error)
        assert handled is False
        assert result is None

    def test_has_handler(self) -> None:
        """Test has_handler method."""
        handler = ErrorHandler()

        @handler.register("TEST_004")
        async def handle_test(error: AutoGenError) -> None:
            pass

        assert handler.has_handler("TEST_004") is True
        assert handler.has_handler("UNREGISTERED") is False

    def test_unregister(self) -> None:
        """Test unregistering handlers."""
        handler = ErrorHandler()

        @handler.register("TEST_005")
        async def handle_test(error: AutoGenError) -> None:
            pass

        assert handler.unregister("TEST_005") is True
        assert handler.has_handler("TEST_005") is False
        assert handler.unregister("TEST_005") is False

    def test_clear(self) -> None:
        """Test clearing all handlers."""
        handler = ErrorHandler()

        @handler.register("TEST_006")
        async def handle_test(error: AutoGenError) -> None:
            pass

        handler.clear()
        assert handler.has_handler("TEST_006") is False

    def test_get_registered_codes(self) -> None:
        """Test getting registered error codes."""
        handler = ErrorHandler()

        @handler.register("TEST_007")
        async def handle_test1(error: AutoGenError) -> None:
            pass

        @handler.register("TEST_008")
        async def handle_test2(error: AutoGenError) -> None:
            pass

        codes = handler.get_registered_codes()
        assert "TEST_007" in codes
        assert "TEST_008" in codes

    def test_global_error_handler_exists(self) -> None:
        """Test that global error_handler exists."""
        assert error_handler is not None
        assert isinstance(error_handler, ErrorHandler)


class TestExceptionHierarchy:
    """Tests for the exception hierarchy structure."""

    def test_agent_errors_hierarchy(self) -> None:
        """Test agent error hierarchy."""
        error = AgentNotFoundError("test")
        assert isinstance(error, AgentError)
        assert isinstance(error, AutoGenError)
        assert isinstance(error, Exception)

    def test_model_errors_hierarchy(self) -> None:
        """Test model error hierarchy."""
        error = RateLimitError()
        assert isinstance(error, ModelError)
        assert isinstance(error, AutoGenError)
        assert isinstance(error, Exception)

    def test_tool_errors_hierarchy(self) -> None:
        """Test tool error hierarchy."""
        error = ToolNotFoundError("test")
        assert isinstance(error, ToolError)
        assert isinstance(error, AutoGenError)
        assert isinstance(error, Exception)

    def test_runtime_errors_hierarchy(self) -> None:
        """Test runtime error hierarchy."""
        error = MessageDroppedError()
        assert isinstance(error, AutoGenRuntimeError)
        assert isinstance(error, AutoGenError)
        assert isinstance(error, Exception)

    def test_catching_base_exception(self) -> None:
        """Test catching all AutoGen errors with base class."""
        errors = [
            AgentNotFoundError("test"),
            RateLimitError(),
            ToolNotFoundError("test"),
            MessageDroppedError(),
        ]

        for error in errors:
            try:
                raise error
            except AutoGenError as e:
                assert e.error_code is not None

    def test_catching_specific_category(self) -> None:
        """Test catching specific error categories."""
        agent_errors = [
            AgentNotFoundError("test"),
            HandlerNotFoundError("agent", "msg"),
            AgentInitializationError("test"),
        ]

        for error in agent_errors:
            try:
                raise error
            except AgentError as e:
                assert "AGENT" in e.error_code


class TestErrorCodeUsage:
    """Tests for using error codes in practice."""

    def test_programmatic_error_handling(self) -> None:
        """Test using error codes for programmatic handling."""
        error = RateLimitError(retry_after=30)

        if error.error_code == ErrorCode.RATE_LIMIT:
            retry_after = error.context.get("retry_after", 60)
            assert retry_after == 30

    def test_recoverable_errors(self) -> None:
        """Test identifying recoverable errors."""
        recoverable_errors = [
            RateLimitError(),
            ToolExecutionError("test", RuntimeError()),
            QueueFullError(),
        ]

        for error in recoverable_errors:
            assert error.recoverable is True

    def test_non_recoverable_errors(self) -> None:
        """Test identifying non-recoverable errors."""
        non_recoverable_errors = [
            AgentNotFoundError("test"),
            ModelAuthenticationError("openai"),
            ToolNotFoundError("test"),
        ]

        for error in non_recoverable_errors:
            assert error.recoverable is False


class TestErrorLogging:
    """Tests for error logging functionality."""

    def test_error_to_dict_for_logging(self) -> None:
        """Test converting errors to dict for structured logging."""
        error = ContextLengthError(tokens=10000, limit=8000)
        log_dict = error.to_dict()

        # Verify all required fields for logging
        assert "error_code" in log_dict
        assert "message" in log_dict
        assert "context" in log_dict
        assert "recoverable" in log_dict
        assert "suggestion" in log_dict

    def test_nested_context(self) -> None:
        """Test errors with nested context."""
        error = AutoGenError(
            "Complex error",
            error_code="TEST",
            context={
                "outer": {
                    "inner": "value"
                },
                "list": [1, 2, 3]
            }
        )
        log_dict = error.to_dict()
        assert log_dict["context"]["outer"]["inner"] == "value"
        assert log_dict["context"]["list"] == [1, 2, 3]
