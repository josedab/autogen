---
myst:
  html_meta:
    "description lang=en": |
      Composition Helpers - High-level convenience functions for creating agents and teams with minimal boilerplate
---

# Composition Helpers

Composition helpers are high-level convenience functions that reduce boilerplate when creating common agent patterns. They provide sensible defaults while remaining fully customizable.

## Installation

Composition helpers are included in the `autogen-agentchat` package:

```bash
pip install autogen-agentchat
```

You'll also need a model provider:

```bash
# For OpenAI models
pip install autogen-ext[openai]

# For Anthropic models
pip install autogen-ext[anthropic]
```

## Quick Start

### Creating an Agent

The `quick_agent` function creates an agent with sensible defaults:

```python
from autogen_agentchat import quick_agent

# Minimal setup - uses gpt-4o by default
agent = quick_agent("assistant")

# Run the agent
result = await agent.run("What is the capital of France?")
print(result.messages[-1].content)
```

### Creating a Team

The `quick_team` function creates teams with common patterns:

```python
from autogen_agentchat import quick_agent, quick_team

# Create agents
researcher = quick_agent("researcher", system_message="Find information")
analyst = quick_agent("analyst", system_message="Analyze findings")

# Create a round-robin team
team = quick_team([researcher, analyst], max_messages=6)

# Run the team
result = await team.run(task="Research AI trends")
```

### Pipeline Processing

The `pipeline` function runs agents sequentially:

```python
from autogen_agentchat import quick_agent, pipeline

drafter = quick_agent("drafter")
reviewer = quick_agent("reviewer", system_message="Review and improve")

result = await pipeline(
    drafter, reviewer,
    task="Write a blog post about AI"
)
```

## Detailed Usage

### quick_agent

Creates an agent with sensible defaults.

**Parameters:**

- `name` (str): Agent name (must be valid Python identifier)
- `model` (str): Model identifier (default: "gpt-4o")
- `system_message` (str | None): System prompt
- `tools` (list | None): List of tools (functions or Tool objects)
- `api_key` (str | None): API key (defaults to env var)
- `model_client` (ChatCompletionClient | None): Pre-configured client
- `description` (str | None): Agent description
- `handoffs` (list[str] | None): Handoff targets for Swarm teams
- `reflect_on_tool_use` (bool | None): Whether to reflect on tool results

**Examples:**

```python
from autogen_agentchat import quick_agent

# Basic agent
agent = quick_agent("helper")

# Agent with custom model
agent = quick_agent("helper", model="gpt-4o-mini")

# Agent with Claude
agent = quick_agent("helper", model="claude")

# Agent with tools
def search(query: str) -> str:
    """Search for information."""
    return f"Results for {query}"

agent = quick_agent(
    "researcher",
    tools=[search],
    system_message="You are a research assistant."
)

# Agent with handoffs (for Swarm teams)
coordinator = quick_agent(
    "coordinator",
    handoffs=["worker", "reviewer"],
    system_message="Coordinate tasks between agents"
)
```

### Model Shortcuts

The helpers support model shortcuts for convenience:

| Shortcut | Full Model Name |
|----------|----------------|
| `gpt4` | gpt-4 |
| `gpt4o` | gpt-4o |
| `gpt4o-mini` | gpt-4o-mini |
| `gpt35` | gpt-3.5-turbo |
| `claude` | claude-sonnet-4-20250514 |
| `sonnet` | claude-sonnet-4-20250514 |
| `opus` | claude-3-opus-20240229 |
| `haiku` | claude-3-5-haiku-20241022 |

```python
# These are equivalent
agent = quick_agent("helper", model="gpt4o")
agent = quick_agent("helper", model="gpt-4o")

# Use Claude
agent = quick_agent("helper", model="claude")
```

### quick_team

Creates a team with common orchestration patterns.

**Parameters:**

- `agents` (list): List of agents or agent names (strings auto-create agents)
- `pattern` (str): Orchestration pattern - "round_robin", "selector", or "swarm"
- `max_messages` (int): Maximum messages before termination (default: 10)
- `max_turns` (int | None): Maximum turns
- `selector_model` (str | None): Model for SelectorGroupChat
- `name` (str | None): Team name
- `description` (str | None): Team description

**Patterns:**

1. **round_robin** (default): Agents take turns in order
2. **selector**: LLM selects the next speaker
3. **swarm**: Agents hand off to each other

**Examples:**

```python
from autogen_agentchat import quick_agent, quick_team

# Round-robin team
team = quick_team([agent1, agent2], pattern="round_robin")

# Selector team (LLM-based routing)
team = quick_team(
    [agent1, agent2, agent3],
    pattern="selector",
    selector_model="gpt-4o-mini"
)

# Swarm team (handoff-based routing)
# Note: agents need handoff configuration
coordinator = quick_agent("coordinator", handoffs=["worker"])
worker = quick_agent("worker", handoffs=["coordinator"])
team = quick_team([coordinator, worker], pattern="swarm")

# Auto-create agents from names
team = quick_team(["researcher", "analyst", "writer"])
```

### pipeline

Runs agents in sequence, passing each agent's output as input to the next.

**Parameters:**

- `*agents`: Agents to run in order
- `task` (str): Initial task
- `cancellation_token` (CancellationToken | None): Optional cancellation

**Examples:**

```python
from autogen_agentchat import quick_agent, pipeline

# Research pipeline
researcher = quick_agent("researcher", tools=[search])
analyst = quick_agent("analyst", system_message="Analyze findings")
writer = quick_agent("writer", system_message="Write summary")

result = await pipeline(
    researcher, analyst, writer,
    task="Research quantum computing trends"
)

# The result contains all messages from all agents
for msg in result.messages:
    print(f"{msg.source}: {msg.content}")
```

## Before and After Comparison

### Before (Traditional Approach)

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
    reflect_on_tool_use=True,
    description="A researcher agent"
)

analyst = AssistantAgent(
    name="analyst",
    model_client=client,
    description="An analyst agent"
)

team = RoundRobinGroupChat(
    participants=[researcher, analyst],
    termination_condition=MaxMessageTermination(6)
)

result = await team.run(task="Research AI trends")
```

### After (With Helpers)

```python
from autogen_agentchat import quick_agent, quick_team

def search(query: str) -> str:
    return f"Results: {query}"

researcher = quick_agent("researcher", tools=[search])
analyst = quick_agent("analyst")

team = quick_team([researcher, analyst], max_messages=6)
result = await team.run(task="Research AI trends")
```

**Line reduction: 24 → 8 (67% reduction)**

## Best Practices

### 1. Use Explicit Model Clients for Production

While auto-detection is convenient for prototyping, use explicit model clients in production:

```python
from autogen_ext.models.openai import OpenAIChatCompletionClient

client = OpenAIChatCompletionClient(
    model="gpt-4o",
    api_key="your-key",
    temperature=0.7
)

agent = quick_agent("assistant", model_client=client)
```

### 2. Provide Descriptive Names and System Messages

```python
agent = quick_agent(
    "code_reviewer",
    system_message="Review code for bugs, security issues, and best practices.",
    description="Expert code reviewer"
)
```

### 3. Use Appropriate Team Patterns

- **round_robin**: When agents have equal expertise and should all contribute
- **selector**: When different agents have different expertise
- **swarm**: When agents need to explicitly hand off tasks

### 4. Handle Pipeline Errors

```python
from autogen_core import CancellationToken

token = CancellationToken()

try:
    result = await pipeline(
        agent1, agent2, agent3,
        task="Complex task",
        cancellation_token=token
    )
except Exception as e:
    token.cancel()
    # Handle error
```

## Migration from Verbose Style

If you have existing code using the verbose style, you can gradually migrate:

1. Replace `OpenAIChatCompletionClient` creation with `quick_agent`
2. Replace `RoundRobinGroupChat` with `quick_team`
3. Replace sequential `agent.run()` calls with `pipeline`

The helpers are backwards compatible - you can mix helper-created agents with traditionally-created ones.

## API Reference

```{eval-rst}
.. autofunction:: autogen_agentchat.quick_agent

.. autofunction:: autogen_agentchat.quick_team

.. autofunction:: autogen_agentchat.pipeline
```
