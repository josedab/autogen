# RFC-0003: Agent Composition Helpers

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Introduce high-level composition helpers that reduce boilerplate when creating common agent patterns. These helpers would provide sensible defaults while remaining customizable.

## Motivation

### Current State

Creating even simple agents requires significant boilerplate:

```python
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import Swarm
from autogen_agentchat.base import Handoff
from autogen_agentchat.conditions import HandoffTermination, MaxMessageTermination
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_core.tools import FunctionTool

# Many imports and configuration for basic setup
agent = AssistantAgent(
    name="assistant",
    model_client=OpenAIChatCompletionClient(
        model="gpt-4o",
        api_key=os.environ.get("OPENAI_API_KEY")
    ),
    system_message="You are a helpful assistant.",
    tools=[FunctionTool(my_func, description="...")],
    reflect_on_tool_use=True,
)
```

### Problems

1. **High barrier to entry**: Too much boilerplate for simple cases
2. **Repeated patterns**: Same configuration in every project
3. **Easy to miss**: Important settings not set
4. **Verbose teams**: Multi-agent setup is complex

## Detailed Design

### Quick Agent Builder

```python
# autogen_agentchat/helpers.py

from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
import os

def quick_agent(
    name: str,
    *,
    model: str = "gpt-4o",
    system_message: str | None = None,
    tools: list = None,
    api_key: str | None = None,
    **kwargs
) -> AssistantAgent:
    """Create an agent with sensible defaults.

    Args:
        name: Agent name
        model: Model identifier (supports shortcuts)
        system_message: Optional system prompt
        tools: List of tools (functions or Tool objects)
        api_key: API key (defaults to env var)

    Returns:
        Configured AssistantAgent
    """
    # Resolve API key
    if api_key is None:
        api_key = os.environ.get("OPENAI_API_KEY")

    # Create model client
    client = OpenAIChatCompletionClient(
        model=model,
        api_key=api_key
    )

    # Convert functions to tools
    processed_tools = []
    if tools:
        for tool in tools:
            if callable(tool) and not isinstance(tool, BaseTool):
                processed_tools.append(FunctionTool(tool))
            else:
                processed_tools.append(tool)

    return AssistantAgent(
        name=name,
        model_client=client,
        system_message=system_message,
        tools=processed_tools if processed_tools else None,
        reflect_on_tool_use=bool(processed_tools),
        **kwargs
    )
```

### Usage

```python
from autogen_agentchat.helpers import quick_agent

# Minimal
agent = quick_agent("assistant")

# With tools
def search(query: str) -> str:
    """Search for information."""
    return f"Results for {query}"

agent = quick_agent(
    "researcher",
    system_message="You are a research assistant.",
    tools=[search]
)

result = await agent.run("Find information on AI")
```

### Team Builder

```python
def quick_team(
    agents: list[AssistantAgent | str],
    *,
    pattern: str = "round_robin",  # or "selector", "swarm"
    max_messages: int = 10,
    selector_model: str | None = None,
) -> Team:
    """Create a team with common patterns.

    Args:
        agents: List of agents or names (auto-created)
        pattern: Orchestration pattern
        max_messages: Maximum messages before termination

    Returns:
        Configured team
    """
    # Convert strings to agents
    processed = []
    for agent in agents:
        if isinstance(agent, str):
            processed.append(quick_agent(agent))
        else:
            processed.append(agent)

    termination = MaxMessageTermination(max_messages)

    if pattern == "round_robin":
        return RoundRobinGroupChat(
            participants=processed,
            termination_condition=termination
        )
    elif pattern == "selector":
        return SelectorGroupChat(
            participants=processed,
            model_client=OpenAIChatCompletionClient(
                model=selector_model or "gpt-4o-mini"
            ),
            termination_condition=termination
        )
    elif pattern == "swarm":
        # Auto-configure handoffs
        for i, agent in enumerate(processed):
            next_agent = processed[(i + 1) % len(processed)]
            # Add handoff to next agent
            ...
        return Swarm(
            participants=processed,
            termination_condition=termination
        )
```

### Pipeline Builder

For sequential processing:

```python
def pipeline(
    *agents: AssistantAgent,
    task: str
) -> TaskResult:
    """Run agents in sequence, passing output as input.

    Args:
        agents: Agents to run in order
        task: Initial task

    Returns:
        Final result
    """
    current_input = task
    all_messages = []

    for agent in agents:
        result = await agent.run(task=current_input)
        all_messages.extend(result.messages)
        # Use last message as next input
        current_input = result.messages[-1].content

    return TaskResult(messages=all_messages)
```

### Usage

```python
from autogen_agentchat.helpers import quick_agent, pipeline

researcher = quick_agent("researcher", tools=[search])
analyst = quick_agent("analyst", system_message="Analyze findings")
writer = quick_agent("writer", system_message="Write summary")

result = await pipeline(
    researcher, analyst, writer,
    task="Research quantum computing trends"
)
```

## Example Usage

### Before (Current)

```python
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_agentchat.conditions import MaxMessageTermination
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_core.tools import FunctionTool

def search(query: str) -> str:
    return f"Results: {query}"

client = OpenAIChatCompletionClient(model="gpt-4o")

researcher = AssistantAgent(
    name="researcher",
    model_client=client,
    tools=[FunctionTool(search, description="Search")],
    reflect_on_tool_use=True
)

analyst = AssistantAgent(
    name="analyst",
    model_client=client
)

team = RoundRobinGroupChat(
    participants=[researcher, analyst],
    termination_condition=MaxMessageTermination(6)
)

result = await team.run(task="Research AI trends")
```

### After (With Helpers)

```python
from autogen_agentchat.helpers import quick_agent, quick_team

def search(query: str) -> str:
    return f"Results: {query}"

researcher = quick_agent("researcher", tools=[search])
analyst = quick_agent("analyst")

team = quick_team([researcher, analyst], max_messages=6)
result = await team.run(task="Research AI trends")
```

**Line reduction: 24 → 8 (67% reduction)**

## Implementation Plan

### Phase 1: Core Helpers (3 days)
1. Implement `quick_agent`
2. Implement `quick_team`
3. Implement `pipeline`

### Phase 2: Model Shortcuts (1 day)
1. Model name shortcuts ("gpt4", "claude", etc.)
2. Auto-detection from environment

### Phase 3: Documentation (1 day)
1. Usage examples
2. Best practices
3. Migration from verbose style

**Total Effort:** 5 dev-days

## Backwards Compatibility

- **Purely additive**: No changes to existing APIs
- **Optional usage**: Helpers are convenience, not required
- **Full access**: Can always drop to verbose APIs

## Alternatives Considered

### 1. Configuration Files

YAML-based agent definition.

**Kept as complementary:** Good for deployment, but code-first is more discoverable for getting started.

### 2. Builder Pattern

```python
agent = AgentBuilder().name("x").model("y").tool(z).build()
```

**Rejected because:**
- More verbose than function calls
- Less Pythonic
- Type hints harder to leverage

## Open Questions

1. **Should helpers be in a separate package?**
   - Keeps main API clean
   - But adds import complexity

2. **How to handle non-OpenAI models?**
   - Detect from model name
   - Or require explicit client

3. **Should we add CLI for quick prototyping?**
   - `autogen run "Task here"`
   - Great for demos

## Success Criteria

- [ ] 50%+ reduction in boilerplate for common cases
- [ ] All examples in docs work with helpers
- [ ] No performance overhead
- [ ] Full customization still possible

## References

- Inspired by FastAPI's minimal setup approach
- Current AssistantAgent: [`_assistant_agent.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py)
