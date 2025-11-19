"""
AutoGen Unified Error Handling Framework

This module provides a comprehensive exception hierarchy with structured error codes,
context information, and recovery patterns for the AutoGen framework.

RFC Reference: RFC-0004 - Unified Error Handling Framework
"""

from __future__ import annotations

from typing import Any

__all__ = [
    # Base exception
    "AutoGenError",
    # Error codes
    "ErrorCode",
    # Agent errors
    "AgentError",
    "AgentNotFoundError",
    "HandlerNotFoundError",
    "AgentInitializationError",
    # Model errors
    "ModelError",
    "RateLimitError",
    "ContextLengthError",
    "InvalidModelResponseError",
    "ModelAuthenticationError",
    # Tool errors
    "ToolError",
    "ToolNotFoundError",
    "ToolExecutionError",
    "ToolTimeoutError",
    # Runtime errors
    "AutoGenRuntimeError",
    "MessageDroppedError",
    "QueueFullError",
    "SubscriptionError",
    # Legacy exceptions (deprecated, for backwards compatibility)
    "CantHandleException",
    "UndeliverableException",
    "MessageDroppedException",
    "NotAccessibleError",
]


class ErrorCode:
    """Standard error codes for programmatic error handling.

    Error code format: CATEGORY_NNNN where:
    - CATEGORY indicates the error category (AGENT, MODEL, TOOL, RUNTIME)
    - NNNN is a 4-digit numeric code
    """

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
    UNDELIVERABLE = "RUNTIME_4004"
    NOT_ACCESSIBLE = "RUNTIME_4005"


class AutoGenError(Exception):
    """Base exception for all AutoGen errors.

    This exception provides a structured error format with:
    - Error codes for programmatic handling
    - Context information for debugging
    - Recovery hints and suggestions
    - Indication of whether the error is recoverable

    Args:
        message: Human-readable error message
        error_code: Standardized error code (see ErrorCode class)
        context: Additional context information as a dictionary
        cause: The underlying exception that caused this error
        recoverable: Whether this error can be recovered from
        suggestion: Hint for how to resolve this error

    Example:
        >>> try:
        ...     raise AutoGenError(
        ...         "Something went wrong",
        ...         error_code="CUSTOM_ERROR",
        ...         context={"key": "value"},
        ...         recoverable=True,
        ...         suggestion="Try again later"
        ...     )
        ... except AutoGenError as e:
        ...     print(f"[{e.error_code}] {e}")
        ...     if e.recoverable:
        ...         print(f"Suggestion: {e.suggestion}")
    """

    def __init__(
        self,
        message: str,
        *,
        error_code: str,
        context: dict[str, Any] | None = None,
        cause: Exception | None = None,
        recoverable: bool = False,
        suggestion: str | None = None,
    ):
        super().__init__(message)
        self.error_code = error_code
        self.context = context or {}
        self.cause = cause
        self.recoverable = recoverable
        self.suggestion = suggestion

    def to_dict(self) -> dict[str, Any]:
        """Convert the exception to a dictionary for logging/serialization.

        Returns:
            Dictionary containing error details suitable for logging or JSON serialization.
        """
        return {
            "error_code": self.error_code,
            "message": str(self),
            "context": self.context,
            "recoverable": self.recoverable,
            "suggestion": self.suggestion,
        }

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"message={str(self)!r}, "
            f"error_code={self.error_code!r}, "
            f"recoverable={self.recoverable})"
        )


# =============================================================================
# Agent Errors
# =============================================================================


class AgentError(AutoGenError):
    """Base exception for agent-related errors."""

    pass


class AgentNotFoundError(AgentError):
    """Raised when a requested agent type is not registered.

    Args:
        agent_type: The agent type that was not found
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, agent_type: str, **kwargs: Any):
        super().__init__(
            f"Agent type '{agent_type}' not found",
            error_code=ErrorCode.AGENT_NOT_FOUND,
            context={"agent_type": agent_type},
            suggestion="Register the agent with runtime.register_factory()",
            **kwargs,
        )


class HandlerNotFoundError(AgentError):
    """Raised when no handler is found for a message type.

    Args:
        agent_id: The ID of the agent that doesn't have the handler
        message_type: The message type that has no handler
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, agent_id: str, message_type: str, **kwargs: Any):
        super().__init__(
            f"No handler for {message_type} in {agent_id}",
            error_code=ErrorCode.HANDLER_NOT_FOUND,
            context={"agent_id": agent_id, "message_type": message_type},
            suggestion="Add a @message_handler for this type",
            **kwargs,
        )


class AgentInitializationError(AgentError):
    """Raised when an agent fails to initialize.

    Args:
        agent_type: The agent type that failed to initialize
        cause: The underlying exception
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, agent_type: str, cause: Exception | None = None, **kwargs: Any):
        super().__init__(
            f"Failed to initialize agent '{agent_type}': {cause}",
            error_code=ErrorCode.AGENT_INIT_FAILED,
            context={"agent_type": agent_type},
            cause=cause,
            suggestion="Check the agent factory and constructor",
            **kwargs,
        )


# =============================================================================
# Model Errors
# =============================================================================


class ModelError(AutoGenError):
    """Base exception for model client errors."""

    pass


class RateLimitError(ModelError):
    """Raised when API rate limit is exceeded.

    Args:
        retry_after: Seconds to wait before retrying (if provided by the API)
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, retry_after: float | None = None, **kwargs: Any):
        suggestion = f"Retry after {retry_after}s" if retry_after else "Implement exponential backoff"
        super().__init__(
            "Rate limit exceeded",
            error_code=ErrorCode.RATE_LIMIT,
            context={"retry_after": retry_after},
            recoverable=True,
            suggestion=suggestion,
            **kwargs,
        )


class ContextLengthError(ModelError):
    """Raised when context length exceeds model limits.

    Args:
        tokens: The number of tokens in the context
        limit: The maximum number of tokens allowed
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, tokens: int, limit: int, **kwargs: Any):
        super().__init__(
            f"Context length {tokens} exceeds limit {limit}",
            error_code=ErrorCode.CONTEXT_TOO_LONG,
            context={"tokens": tokens, "limit": limit},
            suggestion="Use TokenLimitedChatCompletionContext or reduce history",
            **kwargs,
        )


class InvalidModelResponseError(ModelError):
    """Raised when the model returns an invalid response.

    Args:
        message: Description of what was invalid
        response: The invalid response (if available)
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, message: str, response: Any = None, **kwargs: Any):
        super().__init__(
            message,
            error_code=ErrorCode.INVALID_RESPONSE,
            context={"response": str(response) if response else None},
            recoverable=True,
            suggestion="Retry the request or check model configuration",
            **kwargs,
        )


class ModelAuthenticationError(ModelError):
    """Raised when model API authentication fails.

    Args:
        provider: The model provider (e.g., 'openai', 'anthropic')
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, provider: str, **kwargs: Any):
        super().__init__(
            f"Authentication failed for {provider}",
            error_code=ErrorCode.AUTH_FAILED,
            context={"provider": provider},
            suggestion="Check your API key and permissions",
            **kwargs,
        )


# =============================================================================
# Tool Errors
# =============================================================================


class ToolError(AutoGenError):
    """Base exception for tool execution errors."""

    pass


class ToolNotFoundError(ToolError):
    """Raised when a requested tool is not registered.

    Args:
        tool_name: The name of the tool that was not found
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, tool_name: str, **kwargs: Any):
        super().__init__(
            f"Tool '{tool_name}' not found",
            error_code=ErrorCode.TOOL_NOT_FOUND,
            context={"tool_name": tool_name},
            suggestion="Register the tool before using it",
            **kwargs,
        )


class ToolExecutionError(ToolError):
    """Raised when tool execution fails.

    Args:
        tool_name: The name of the tool that failed
        cause: The underlying exception
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, tool_name: str, cause: Exception, **kwargs: Any):
        super().__init__(
            f"Tool '{tool_name}' failed: {cause}",
            error_code=ErrorCode.TOOL_EXECUTION_FAILED,
            context={"tool_name": tool_name},
            cause=cause,
            recoverable=True,
            suggestion="Check tool implementation and inputs",
            **kwargs,
        )


class ToolTimeoutError(ToolError):
    """Raised when tool execution times out.

    Args:
        tool_name: The name of the tool that timed out
        timeout: The timeout value in seconds
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, tool_name: str, timeout: float, **kwargs: Any):
        super().__init__(
            f"Tool '{tool_name}' timed out after {timeout}s",
            error_code=ErrorCode.TOOL_TIMEOUT,
            context={"tool_name": tool_name, "timeout": timeout},
            recoverable=True,
            suggestion="Increase timeout or optimize tool execution",
            **kwargs,
        )


# =============================================================================
# Runtime Errors
# =============================================================================


class AutoGenRuntimeError(AutoGenError):
    """Base exception for runtime errors.

    Note: Named AutoGenRuntimeError to avoid conflict with Python's built-in RuntimeError.
    """

    pass


class MessageDroppedError(AutoGenRuntimeError):
    """Raised when a message is dropped.

    Args:
        reason: The reason the message was dropped
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, reason: str = "Message was dropped", **kwargs: Any):
        super().__init__(
            reason,
            error_code=ErrorCode.MESSAGE_DROPPED,
            context={"reason": reason},
            suggestion="Check intervention handlers and message routing",
            **kwargs,
        )


class QueueFullError(AutoGenRuntimeError):
    """Raised when a message queue is full.

    Args:
        queue_name: The name of the queue that is full
        max_size: The maximum size of the queue
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, queue_name: str = "default", max_size: int | None = None, **kwargs: Any):
        context = {"queue_name": queue_name}
        if max_size is not None:
            context["max_size"] = max_size
        super().__init__(
            f"Message queue '{queue_name}' is full",
            error_code=ErrorCode.QUEUE_FULL,
            context=context,
            recoverable=True,
            suggestion="Increase queue size or process messages faster",
            **kwargs,
        )


class SubscriptionError(AutoGenRuntimeError):
    """Raised when a subscription operation fails.

    Args:
        message: Description of the subscription error
        topic: The topic involved (if applicable)
        **kwargs: Additional arguments passed to AutoGenError
    """

    def __init__(self, message: str, topic: str | None = None, **kwargs: Any):
        context = {}
        if topic:
            context["topic"] = topic
        super().__init__(
            message,
            error_code=ErrorCode.SUBSCRIPTION_FAILED,
            context=context,
            suggestion="Check subscription configuration and topic existence",
            **kwargs,
        )


# =============================================================================
# Legacy Exceptions (Deprecated - For Backwards Compatibility)
# =============================================================================


class CantHandleException(HandlerNotFoundError):
    """Deprecated: Use HandlerNotFoundError instead.

    This exception is maintained for backwards compatibility.
    Raised when a handler can't handle the exception.
    """

    def __init__(self, message: str = "Handler can't handle this message"):
        # For backwards compatibility, accept a simple message
        super().__init__(
            agent_id="unknown",
            message_type="unknown",
        )
        # Override the message with the provided one
        self.args = (message,)


class UndeliverableException(AutoGenRuntimeError):
    """Raised when a message can't be delivered.

    This exception is maintained for backwards compatibility.
    """

    def __init__(self, message: str = "Message could not be delivered"):
        super().__init__(
            message,
            error_code=ErrorCode.UNDELIVERABLE,
            suggestion="Check agent registration and message routing",
        )


class MessageDroppedException(MessageDroppedError):
    """Deprecated: Use MessageDroppedError instead.

    This exception is maintained for backwards compatibility.
    Raised when a message is dropped.
    """

    def __init__(self, message: str = "Message was dropped"):
        super().__init__(reason=message)


class NotAccessibleError(AutoGenRuntimeError):
    """Raised when trying to access a value that is not accessible.

    For example, if a value is remote and cannot be accessed locally.
    """

    def __init__(self, message: str = "Value is not accessible"):
        super().__init__(
            message,
            error_code=ErrorCode.NOT_ACCESSIBLE,
            suggestion="Check if the value is available locally",
        )
