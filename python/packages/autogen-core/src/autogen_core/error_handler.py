"""
Centralized Error Handler for AutoGen

This module provides a centralized error handling mechanism that allows
registration of custom handlers for specific error codes.

RFC Reference: RFC-0004 - Unified Error Handling Framework
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from .exceptions import AutoGenError

__all__ = ["ErrorHandler", "error_handler"]


class ErrorHandler:
    """Centralized error handler with support for custom error handlers.

    The ErrorHandler allows registering async handlers for specific error codes.
    When an error is handled, the registered handler for its error code is called.
    If no handler is registered, the error is re-raised.

    Example:
        >>> handler = ErrorHandler()
        >>>
        >>> @handler.register("RATE_LIMIT")
        ... async def handle_rate_limit(error):
        ...     retry_after = error.context.get("retry_after", 60)
        ...     await asyncio.sleep(retry_after)
        ...     return "retry"
        >>>
        >>> # Later, when handling errors:
        >>> try:
        ...     result = await some_operation()
        ... except AutoGenError as e:
        ...     action = await handler.handle(e)
        ...     if action == "retry":
        ...         # Retry the operation
        ...         pass
    """

    def __init__(self) -> None:
        """Initialize an empty error handler."""
        self._handlers: dict[str, Callable[[AutoGenError], Awaitable[Any]]] = {}

    def register(
        self, error_code: str
    ) -> Callable[[Callable[[AutoGenError], Awaitable[Any]]], Callable[[AutoGenError], Awaitable[Any]]]:
        """Decorator to register a handler for a specific error code.

        Args:
            error_code: The error code to handle (e.g., "RATE_LIMIT", "AGENT_1001")

        Returns:
            A decorator that registers the handler function

        Example:
            >>> handler = ErrorHandler()
            >>>
            >>> @handler.register("RATE_LIMIT")
            ... async def handle_rate_limit(error):
            ...     await asyncio.sleep(error.context.get("retry_after", 60))
            ...     return "retry"
        """

        def decorator(
            func: Callable[[AutoGenError], Awaitable[Any]]
        ) -> Callable[[AutoGenError], Awaitable[Any]]:
            self._handlers[error_code] = func
            return func

        return decorator

    def register_handler(
        self, error_code: str, handler: Callable[[AutoGenError], Awaitable[Any]]
    ) -> None:
        """Register a handler function for a specific error code.

        Args:
            error_code: The error code to handle
            handler: The async function to call when this error occurs

        Example:
            >>> async def my_handler(error):
            ...     print(f"Handling {error.error_code}")
            ...     return "handled"
            >>>
            >>> handler = ErrorHandler()
            >>> handler.register_handler("CUSTOM_ERROR", my_handler)
        """
        self._handlers[error_code] = handler

    def unregister(self, error_code: str) -> bool:
        """Unregister a handler for a specific error code.

        Args:
            error_code: The error code to unregister

        Returns:
            True if a handler was removed, False if no handler was registered
        """
        if error_code in self._handlers:
            del self._handlers[error_code]
            return True
        return False

    def has_handler(self, error_code: str) -> bool:
        """Check if a handler is registered for an error code.

        Args:
            error_code: The error code to check

        Returns:
            True if a handler is registered for this error code
        """
        return error_code in self._handlers

    async def handle(self, error: AutoGenError) -> Any:
        """Handle an error using the registered handler.

        If a handler is registered for the error's error_code, it will be called
        and its return value will be returned. If no handler is registered, the
        error will be re-raised.

        Args:
            error: The AutoGenError to handle

        Returns:
            The return value from the registered handler

        Raises:
            AutoGenError: If no handler is registered for the error code
        """
        if error.error_code in self._handlers:
            return await self._handlers[error.error_code](error)
        raise error

    async def try_handle(self, error: AutoGenError) -> tuple[bool, Any]:
        """Try to handle an error, returning success status.

        Unlike `handle()`, this method won't raise the error if no handler
        is registered. Instead, it returns a tuple indicating success.

        Args:
            error: The AutoGenError to handle

        Returns:
            A tuple of (handled: bool, result: Any). If handled is False,
            result will be None.
        """
        if error.error_code in self._handlers:
            result = await self._handlers[error.error_code](error)
            return (True, result)
        return (False, None)

    def clear(self) -> None:
        """Remove all registered handlers."""
        self._handlers.clear()

    def get_registered_codes(self) -> list[str]:
        """Get a list of all registered error codes.

        Returns:
            List of error codes that have registered handlers
        """
        return list(self._handlers.keys())


# Global error handler instance for convenience
error_handler = ErrorHandler()
"""Global error handler instance.

This can be used as a default error handler across the application.

Example:
    >>> from autogen_core.error_handler import error_handler
    >>>
    >>> @error_handler.register("RATE_LIMIT")
    ... async def handle_rate_limit(error):
    ...     await asyncio.sleep(60)
    ...     return "retry"
"""
