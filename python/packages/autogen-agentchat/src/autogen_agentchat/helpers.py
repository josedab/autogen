"""
High-level composition helpers for creating common agent patterns with minimal boilerplate.

This module provides convenience functions that reduce the code required to set up
agents and teams while maintaining full customization capabilities.
"""

import os
from typing import Any, Callable, Awaitable, Sequence

from autogen_core import CancellationToken
from autogen_core.models import ChatCompletionClient
from autogen_core.tools import BaseTool, FunctionTool

from .agents import AssistantAgent
from .base import ChatAgent, TaskResult, Team
from .conditions import MaxMessageTermination, HandoffTermination
from .messages import HandoffMessage
from .teams import RoundRobinGroupChat, SelectorGroupChat, Swarm


# Model shortcuts mapping
MODEL_SHORTCUTS: dict[str, str] = {
    # OpenAI shortcuts
    "gpt4": "gpt-4",
    "gpt4o": "gpt-4o",
    "gpt4o-mini": "gpt-4o-mini",
    "gpt4-turbo": "gpt-4-turbo",
    "gpt35": "gpt-3.5-turbo",
    "gpt35-turbo": "gpt-3.5-turbo",
    "o1": "o1",
    "o1-mini": "o1-mini",
    "o1-preview": "o1-preview",
    "o3-mini": "o3-mini",
    # Claude shortcuts
    "claude": "claude-sonnet-4-20250514",
    "claude-sonnet": "claude-sonnet-4-20250514",
    "claude-opus": "claude-3-opus-20240229",
    "claude-haiku": "claude-3-5-haiku-20241022",
    # Common aliases
    "sonnet": "claude-sonnet-4-20250514",
    "opus": "claude-3-opus-20240229",
    "haiku": "claude-3-5-haiku-20241022",
}


def _resolve_model(model: str) -> str:
    """Resolve model shortcuts to full model names."""
    return MODEL_SHORTCUTS.get(model.lower(), model)


def _detect_model_client(model: str, api_key: str | None = None) -> ChatCompletionClient:
    """Auto-detect and create the appropriate model client based on model name."""
    resolved = _resolve_model(model)

    # Detect Anthropic models
    if resolved.startswith("claude") or model.lower() in ("sonnet", "opus", "haiku"):
        try:
            from autogen_ext.models.anthropic import AnthropicChatCompletionClient
        except ImportError as e:
            raise ImportError(
                "AnthropicChatCompletionClient requires autogen-ext with anthropic extras. "
                "Install with: pip install autogen-ext[anthropic]"
            ) from e

        if api_key is None:
            api_key = os.environ.get("ANTHROPIC_API_KEY")

        return AnthropicChatCompletionClient(
            model=resolved,
            api_key=api_key,
        )

    # Default to OpenAI
    try:
        from autogen_ext.models.openai import OpenAIChatCompletionClient
    except ImportError as e:
        raise ImportError(
            "OpenAIChatCompletionClient requires autogen-ext with openai extras. "
            "Install with: pip install autogen-ext[openai]"
        ) from e

    if api_key is None:
        api_key = os.environ.get("OPENAI_API_KEY")

    return OpenAIChatCompletionClient(
        model=resolved,
        api_key=api_key,
    )


def quick_agent(
    name: str,
    *,
    model: str = "gpt-4o",
    system_message: str | None = None,
    tools: list[BaseTool[Any, Any] | Callable[..., Any] | Callable[..., Awaitable[Any]]] | None = None,
    api_key: str | None = None,
    model_client: ChatCompletionClient | None = None,
    description: str | None = None,
    handoffs: list[str] | None = None,
    reflect_on_tool_use: bool | None = None,
    **kwargs: Any,
) -> AssistantAgent:
    """Create an agent with sensible defaults.

    This is a convenience function that reduces boilerplate when creating
    AssistantAgent instances by providing smart defaults and automatic
    model client creation.

    Args:
        name: Agent name. Must be a valid Python identifier.
        model: Model identifier (supports shortcuts like "gpt4", "claude", etc.)
        system_message: Optional system prompt for the agent.
        tools: List of tools. Can be functions (auto-converted to FunctionTool),
            callables, or BaseTool instances.
        api_key: API key (defaults to OPENAI_API_KEY or ANTHROPIC_API_KEY env var).
        model_client: Pre-configured model client (overrides model/api_key).
        description: Agent description for multi-agent scenarios.
        handoffs: List of agent names this agent can hand off to (for Swarm teams).
        reflect_on_tool_use: If True, agent reflects on tool results. Defaults to
            True when tools are provided.
        **kwargs: Additional arguments passed to AssistantAgent.

    Returns:
        Configured AssistantAgent instance.

    Examples:
        Basic agent:
            >>> agent = quick_agent("assistant")

        Agent with custom model:
            >>> agent = quick_agent("helper", model="gpt-4o-mini")

        Agent with tools:
            >>> def search(query: str) -> str:
            ...     '''Search for information.'''
            ...     return f"Results for {query}"
            >>> agent = quick_agent("researcher", tools=[search])

        Agent for Swarm with handoffs:
            >>> agent = quick_agent(
            ...     "coordinator",
            ...     system_message="Coordinate tasks between agents",
            ...     handoffs=["worker", "reviewer"]
            ... )
    """
    # Create model client if not provided
    if model_client is None:
        model_client = _detect_model_client(model, api_key)

    # Convert functions to tools
    processed_tools: list[BaseTool[Any, Any]] | None = None
    if tools:
        processed_tools = []
        for tool in tools:
            if callable(tool) and not isinstance(tool, BaseTool):
                # Auto-convert functions to FunctionTool
                processed_tools.append(FunctionTool(tool))
            else:
                processed_tools.append(tool)

    # Set reflect_on_tool_use default
    if reflect_on_tool_use is None:
        reflect_on_tool_use = bool(processed_tools)

    # Set default description if not provided
    if description is None:
        description = f"An assistant agent named {name}"

    return AssistantAgent(
        name=name,
        model_client=model_client,
        system_message=system_message,
        tools=processed_tools,
        description=description,
        handoffs=handoffs,
        reflect_on_tool_use=reflect_on_tool_use,
        **kwargs
    )


def quick_team(
    agents: list[ChatAgent | str],
    *,
    pattern: str = "round_robin",
    max_messages: int = 10,
    max_turns: int | None = None,
    selector_model: str | None = None,
    selector_api_key: str | None = None,
    name: str | None = None,
    description: str | None = None,
    **kwargs: Any,
) -> Team:
    """Create a team with common patterns.

    This is a convenience function that simplifies team creation by providing
    sensible defaults for common orchestration patterns.

    Args:
        agents: List of agents or agent names (strings are auto-created as basic agents).
        pattern: Orchestration pattern - "round_robin", "selector", or "swarm".
        max_messages: Maximum messages before termination.
        max_turns: Maximum turns (one turn = each agent speaks once).
        selector_model: Model for SelectorGroupChat (defaults to "gpt-4o-mini").
        selector_api_key: API key for selector model.
        name: Team name.
        description: Team description.
        **kwargs: Additional arguments passed to the team constructor.

    Returns:
        Configured team instance.

    Examples:
        Basic round-robin team:
            >>> team = quick_team([agent1, agent2])

        Auto-create agents from names:
            >>> team = quick_team(["researcher", "analyst", "writer"])

        Selector team (LLM-based routing):
            >>> team = quick_team(
            ...     [agent1, agent2, agent3],
            ...     pattern="selector",
            ...     selector_model="gpt-4o-mini"
            ... )

        Swarm team (handoff-based routing):
            >>> team = quick_team(
            ...     [coordinator, worker, reviewer],
            ...     pattern="swarm"
            ... )
    """
    # Convert strings to agents
    processed_agents: list[ChatAgent] = []
    for agent in agents:
        if isinstance(agent, str):
            processed_agents.append(quick_agent(agent))
        else:
            processed_agents.append(agent)

    termination = MaxMessageTermination(max_messages)

    if pattern == "round_robin":
        return RoundRobinGroupChat(
            participants=processed_agents,
            termination_condition=termination,
            max_turns=max_turns,
            name=name,
            description=description,
            **kwargs
        )
    elif pattern == "selector":
        # Create selector model client
        selector_model_resolved = selector_model or "gpt-4o-mini"
        selector_client = _detect_model_client(selector_model_resolved, selector_api_key)

        return SelectorGroupChat(
            participants=processed_agents,
            model_client=selector_client,
            termination_condition=termination,
            max_turns=max_turns,
            name=name,
            description=description,
            **kwargs
        )
    elif pattern == "swarm":
        # For swarm, also add handoff termination
        handoff_termination = HandoffTermination(
            target=[agent.name for agent in processed_agents]
        )
        combined_termination = termination | handoff_termination

        return Swarm(
            participants=processed_agents,
            termination_condition=combined_termination,
            max_turns=max_turns,
            name=name,
            description=description,
            **kwargs
        )
    else:
        raise ValueError(
            f"Unknown pattern: {pattern}. "
            f"Supported patterns: 'round_robin', 'selector', 'swarm'"
        )


async def pipeline(
    *agents: ChatAgent,
    task: str,
    cancellation_token: CancellationToken | None = None,
) -> TaskResult:
    """Run agents in sequence, passing output as input.

    Each agent receives the output of the previous agent as its task.
    This is useful for sequential processing pipelines.

    Args:
        *agents: Agents to run in order.
        task: Initial task to give to the first agent.
        cancellation_token: Optional cancellation token.

    Returns:
        TaskResult containing all messages from all agents.

    Examples:
        Research pipeline:
            >>> researcher = quick_agent("researcher", tools=[search])
            >>> analyst = quick_agent("analyst", system_message="Analyze findings")
            >>> writer = quick_agent("writer", system_message="Write summary")
            >>> result = await pipeline(
            ...     researcher, analyst, writer,
            ...     task="Research quantum computing trends"
            ... )

        Two-stage processing:
            >>> drafter = quick_agent("drafter")
            >>> reviewer = quick_agent("reviewer", system_message="Review and improve")
            >>> result = await pipeline(
            ...     drafter, reviewer,
            ...     task="Write a blog post about AI"
            ... )
    """
    if not agents:
        raise ValueError("At least one agent is required for pipeline")

    from .messages import BaseChatMessage, BaseAgentEvent

    all_messages: list[BaseAgentEvent | BaseChatMessage] = []
    current_input = task

    for agent in agents:
        result = await agent.run(
            task=current_input,
            cancellation_token=cancellation_token
        )
        all_messages.extend(result.messages)

        # Get the content from the last message to pass to next agent
        if result.messages:
            last_message = result.messages[-1]
            if hasattr(last_message, 'content'):
                current_input = str(last_message.content)
            elif hasattr(last_message, 'to_model_text'):
                current_input = last_message.to_model_text()
            else:
                # Fallback: convert to string
                current_input = str(last_message)

    return TaskResult(
        messages=all_messages,
        stop_reason="Pipeline completed"
    )


__all__ = [
    "quick_agent",
    "quick_team",
    "pipeline",
    "MODEL_SHORTCUTS",
]
