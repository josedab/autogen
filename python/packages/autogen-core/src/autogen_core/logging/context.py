"""Correlation context for structured logging.

This module provides thread-safe context management for correlation IDs
and session IDs that propagate through message flows.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Generator

# Context variables for correlation
_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_session_id: ContextVar[str | None] = ContextVar("session_id", default=None)


class LogContext:
    """Static class for managing logging context.

    Provides methods to get and set correlation and session IDs that
    are propagated through async contexts.

    Example:
        >>> from autogen_core.logging import LogContext
        >>> LogContext.set_correlation_id("abc-123")
        >>> LogContext.get_correlation_id()
        'abc-123'
        >>> with LogContext.correlation_scope("xyz-789"):
        ...     LogContext.get_correlation_id()
        'xyz-789'
        >>> LogContext.get_correlation_id()
        'abc-123'
    """

    @staticmethod
    def set_correlation_id(id: str) -> None:
        """Set the current correlation ID.

        Args:
            id: The correlation ID to set.
        """
        _correlation_id.set(id)

    @staticmethod
    def get_correlation_id() -> str | None:
        """Get the current correlation ID.

        Returns:
            The current correlation ID, or None if not set.
        """
        return _correlation_id.get()

    @staticmethod
    def set_session_id(id: str) -> None:
        """Set the current session ID.

        Args:
            id: The session ID to set.
        """
        _session_id.set(id)

    @staticmethod
    def get_session_id() -> str | None:
        """Get the current session ID.

        Returns:
            The current session ID, or None if not set.
        """
        return _session_id.get()

    @staticmethod
    @contextmanager
    def correlation_scope(id: str) -> Generator[None, None, None]:
        """Context manager for setting a correlation ID scope.

        The correlation ID is set for the duration of the context and
        restored to the previous value when the context exits.

        Args:
            id: The correlation ID to set for this scope.

        Yields:
            None

        Example:
            >>> with LogContext.correlation_scope("request-123"):
            ...     # All events in this scope will have correlation_id="request-123"
            ...     pass
        """
        token = _correlation_id.set(id)
        try:
            yield
        finally:
            _correlation_id.reset(token)

    @staticmethod
    @contextmanager
    def session_scope(id: str) -> Generator[None, None, None]:
        """Context manager for setting a session ID scope.

        The session ID is set for the duration of the context and
        restored to the previous value when the context exits.

        Args:
            id: The session ID to set for this scope.

        Yields:
            None

        Example:
            >>> with LogContext.session_scope("session-456"):
            ...     # All events in this scope will have session_id="session-456"
            ...     pass
        """
        token = _session_id.set(id)
        try:
            yield
        finally:
            _session_id.reset(token)

    @staticmethod
    def clear() -> None:
        """Clear all context values.

        Resets both correlation_id and session_id to None.
        """
        _correlation_id.set(None)
        _session_id.set(None)
