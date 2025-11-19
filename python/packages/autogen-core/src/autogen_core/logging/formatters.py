"""Formatters for structured logging output.

This module provides formatters for outputting log records in various formats,
including JSON for log aggregation systems.
"""

import json
import logging
from datetime import datetime
from typing import Any

from .events import BaseEvent


class JSONFormatter(logging.Formatter):
    """Formatter that outputs log records as JSON.

    When the log message is a BaseEvent instance, all event fields are
    included in the JSON output. For regular string messages, a standard
    JSON structure is used.

    Example output for BaseEvent:
        {
            "timestamp": "2025-11-19T10:30:00.000000+00:00",
            "level": "INFO",
            "logger": "autogen_core.events",
            "event_type": "message",
            "correlation_id": "abc-123",
            ...
        }

    Example output for string message:
        {
            "timestamp": "2025-11-19 10:30:00,000",
            "level": "INFO",
            "logger": "autogen_core",
            "message": "Some log message"
        }
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the JSON formatter."""
        super().__init__(*args, **kwargs)

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as JSON.

        Args:
            record: The log record to format.

        Returns:
            JSON string representation of the log record.
        """
        if isinstance(record.msg, BaseEvent):
            event = record.msg
            # Get the event data as a dict
            event_data = event.model_dump(mode="json")

            # Build the output with standard fields first
            output: dict[str, Any] = {
                "timestamp": event_data.pop("timestamp", datetime.now().isoformat()),
                "level": record.levelname,
                "logger": record.name,
            }

            # Add all event fields
            output.update(event_data)

            return json.dumps(output, default=str)
        else:
            # Handle regular string messages
            return json.dumps(
                {
                    "timestamp": self.formatTime(record),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                },
                default=str,
            )


class TextFormatter(logging.Formatter):
    """Formatter that outputs log records in human-readable text format.

    When the log message is a BaseEvent instance, key fields are extracted
    and formatted for readability. For regular string messages, the standard
    format is used.

    Example output:
        2025-11-19 10:30:00,000 [INFO] autogen_core.events: [message] sender=researcher receiver=analyst stage=send
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the text formatter with default format."""
        if not args and "fmt" not in kwargs:
            kwargs["fmt"] = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        super().__init__(*args, **kwargs)

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as human-readable text.

        Args:
            record: The log record to format.

        Returns:
            Text string representation of the log record.
        """
        if isinstance(record.msg, BaseEvent):
            event = record.msg
            event_data = event.model_dump(mode="json")

            # Build a readable summary
            event_type = event_data.get("event_type", "unknown")
            parts = [f"[{event_type}]"]

            # Add key fields based on event type
            skip_fields = {"timestamp", "event_type", "correlation_id", "session_id", "agent_id"}

            for key, value in event_data.items():
                if key not in skip_fields and value is not None and value != "":
                    # Truncate long values
                    str_value = str(value)
                    if len(str_value) > 50:
                        str_value = str_value[:47] + "..."
                    parts.append(f"{key}={str_value}")

            # Add correlation ID if present
            if event_data.get("correlation_id"):
                parts.append(f"(corr={event_data['correlation_id'][:8]})")

            record.msg = " ".join(parts)
            record.args = ()

        return super().format(record)
