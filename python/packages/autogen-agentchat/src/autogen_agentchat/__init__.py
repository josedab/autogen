"""
This module provides the main entry point for the autogen_agentchat package.
It includes logger names for trace and event logs, and retrieves the package version.
"""

import importlib.metadata

from .helpers import quick_agent, quick_team, pipeline, MODEL_SHORTCUTS

TRACE_LOGGER_NAME = "autogen_agentchat"
"""Logger name for trace logs."""

EVENT_LOGGER_NAME = "autogen_agentchat.events"
"""Logger name for event logs."""

__version__ = importlib.metadata.version("autogen_agentchat")

__all__ = [
    "TRACE_LOGGER_NAME",
    "EVENT_LOGGER_NAME",
    "__version__",
    "quick_agent",
    "quick_team",
    "pipeline",
    "MODEL_SHORTCUTS",
]
