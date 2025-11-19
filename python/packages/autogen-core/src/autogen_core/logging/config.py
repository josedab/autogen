"""Configuration utilities for AutoGen structured logging.

This module provides functions to easily configure logging across all
AutoGen packages with consistent settings.
"""

import logging
import sys
from typing import Literal

from .formatters import JSONFormatter, TextFormatter


def configure_logging(
    level: str = "INFO",
    format: Literal["json", "text"] = "json",
    output: str = "stderr",
    include_packages: list[str] | None = None,
) -> None:
    """Configure AutoGen logging with structured output.

    Sets up logging handlers and formatters for all AutoGen packages
    with consistent configuration.

    Args:
        level: The logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
            Defaults to "INFO".
        format: Output format - "json" for machine-readable or "text" for
            human-readable. Defaults to "json".
        output: Where to send logs - "stderr", "stdout", or a file path.
            Defaults to "stderr".
        include_packages: List of package names to configure. Defaults to
            ["autogen_core", "autogen_agentchat", "autogen_ext"].

    Example:
        >>> from autogen_core.logging import configure_logging
        >>>
        >>> # Production: JSON to file
        >>> configure_logging(
        ...     level="INFO",
        ...     format="json",
        ...     output="/var/log/autogen/events.log"
        ... )
        >>>
        >>> # Development: Text to console
        >>> configure_logging(
        ...     level="DEBUG",
        ...     format="text"
        ... )
    """
    # Default packages to configure
    if include_packages is None:
        include_packages = ["autogen_core", "autogen_agentchat", "autogen_ext"]

    # Create handler based on output destination
    handler: logging.Handler
    if output == "stderr":
        handler = logging.StreamHandler(sys.stderr)
    elif output == "stdout":
        handler = logging.StreamHandler(sys.stdout)
    else:
        handler = logging.FileHandler(output)

    # Set formatter based on format type
    if format == "json":
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(TextFormatter())

    # Get numeric log level
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Configure each package's logger
    for name in include_packages:
        logger = logging.getLogger(name)
        logger.setLevel(numeric_level)

        # Remove existing handlers to avoid duplicates
        for existing_handler in logger.handlers[:]:
            logger.removeHandler(existing_handler)

        logger.addHandler(handler)

        # Prevent propagation to root logger to avoid duplicate logs
        logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Get a logger for a specific component.

    This is a convenience function that ensures the logger is
    properly namespaced under autogen_core.

    Args:
        name: The name of the component (e.g., "runtime", "tools").

    Returns:
        A configured logger instance.

    Example:
        >>> from autogen_core.logging import get_logger
        >>> logger = get_logger("my_component")
        >>> logger.info("Starting component")
    """
    if not name.startswith("autogen_"):
        name = f"autogen_core.{name}"
    return logging.getLogger(name)


def get_event_logger() -> logging.Logger:
    """Get the event logger for structured events.

    Returns the logger used for structured event logging
    (autogen_core.events).

    Returns:
        The event logger instance.

    Example:
        >>> from autogen_core.logging import get_event_logger, ToolEvent
        >>> event_logger = get_event_logger()
        >>> event_logger.info(ToolEvent.create(
        ...     tool_name="calculator",
        ...     arguments_summary="2 + 2",
        ...     result_summary="4",
        ...     duration_ms=10.5
        ... ))
    """
    return logging.getLogger("autogen_core.events")
