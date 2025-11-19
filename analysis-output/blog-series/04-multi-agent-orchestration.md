# Multi-Agent Orchestration in AutoGen

**Series:** Understanding AutoGen | **Part 4 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- Team patterns: RoundRobin, Selector, Swarm
- How to choose the right orchestration pattern
- Handoffs and termination conditions
- Building custom workflows

---

## Introduction

A single agent can only get you so far. Complex tasks often require multiple specialists working together—a researcher gathering information, an analyst processing it, a writer synthesizing results.

AutoGen provides several patterns for multi-agent orchestration. In this post, we'll explore when to use each pattern, how they work internally, and how to compose them for complex workflows.

---

## The Team Abstraction

All multi-agent patterns implement the `Team` protocol:

```python
class Team(Protocol):
    async def run(
        self,
        task: str | BaseChatMessage,
        *,
        cancellation_token: CancellationToken | None = None
    ) -> TaskResult: ...

    async def run_stream(
        self,
        task: str | BaseChatMessage,
        *,
        cancellation_token: CancellationToken | None = None
    ) -> AsyncGenerator[BaseAgentEvent | BaseChatMessage | TaskResult, None]: ...
```

This means all team patterns can be used interchangeably—start with `RoundRobinGroupChat` for prototyping, switch to `SelectorGroupChat` for production.

---

## Pattern 1: RoundRobinGroupChat

The simplest orchestration—agents take turns in sequence.

```python
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import MaxMessageTermination

# Create specialized agents
researcher = AssistantAgent(
    name="researcher",
    model_client=model_client,
    system_message="You are a research specialist. Find information."
)

analyst = AssistantAgent(
    name="analyst",
    model_client=model_client,
    system_message="You are an analyst. Analyze information."
)

writer = AssistantAgent(
    name="writer",
    model_client=model_client,
    system_message="You are a writer. Synthesize findings."
)

# Create team
team = RoundRobinGroupChat(
    participants=[researcher, analyst, writer],
    termination_condition=MaxMessageTermination(max_messages=6)
)

# Run
result = await team.run(task="Research and report on AI trends")
```

### How It Works

```mermaid
sequenceDiagram
    participant Task
    participant Researcher
    participant Analyst
    participant Writer

    Task->>Researcher: Initial task
    Researcher->>Analyst: Research results
    Analyst->>Writer: Analysis
    Writer->>Researcher: Draft
    Researcher->>Analyst: Feedback
    Analyst->>Writer: Final review
    Writer-->>Task: Complete
```

The order is deterministic: `[researcher, analyst, writer, researcher, analyst, writer, ...]`

### When to Use

- **Fixed pipelines** - Each agent has a clear sequential role
- **Simple debugging** - Predictable message flow
- **Prototyping** - Quick to set up

### Limitations

- No branching logic
- Wastes turns if agent has nothing to add
- Can't skip agents

---

## Pattern 2: SelectorGroupChat

An LLM chooses which agent should speak next based on conversation context.

```python
from autogen_agentchat.teams import SelectorGroupChat

team = SelectorGroupChat(
    participants=[researcher, analyst, writer],
    model_client=selector_model_client,  # LLM for selection
    termination_condition=MaxMessageTermination(max_messages=10)
)

result = await team.run(task="Research AI trends and write a report")
```

### How It Works

After each message, the selector model is prompted:

```
You are a coordinator. Based on the conversation, select the next speaker.

Agents:
- researcher: Research specialist
- analyst: Analyst
- writer: Writer

Conversation:
[Previous messages...]

Select the next speaker by responding with their name.
```

### Configuration Options

```python
team = SelectorGroupChat(
    participants=[...],
    model_client=model_client,
    selector_prompt="Custom selection prompt: {roles} {history}",
    allow_repeated_speaker=True,  # Same agent can go twice
)
```

### When to Use

- **Dynamic conversations** - Agents contribute when relevant
- **Flexible workflows** - LLM determines flow
- **Complex tasks** - Many possible paths

### Limitations

- Additional LLM call per turn (latency + cost)
- Selection can be inconsistent
- Harder to debug

---

## Pattern 3: Swarm

Agents hand off control to each other explicitly using handoff tools.

```python
from autogen_agentchat.teams import Swarm
from autogen_agentchat.base import Handoff

researcher = AssistantAgent(
    name="researcher",
    model_client=model_client,
    handoffs=[
        Handoff(target="analyst", description="Transfer to analyst for data analysis")
    ]
)

analyst = AssistantAgent(
    name="analyst",
    model_client=model_client,
    handoffs=[
        Handoff(target="writer", description="Transfer to writer for report"),
        Handoff(target="researcher", description="Need more research")
    ]
)

writer = AssistantAgent(
    name="writer",
    model_client=model_client,
    handoffs=[
        Handoff(target="analyst", description="Need analysis clarification")
    ]
)

team = Swarm(
    participants=[researcher, analyst, writer],
    termination_condition=MaxMessageTermination(max_messages=15)
)
```

### How It Works

Handoffs are exposed as tools to each agent:

```python
# Agent sees this tool:
{
    "name": "transfer_to_analyst",
    "description": "Transfer to analyst for data analysis",
    "parameters": {
        "context": "Reason for transfer"
    }
}
```

When called, a `HandoffMessage` is emitted and control transfers.

```mermaid
stateDiagram-v2
    [*] --> Researcher
    Researcher --> Analyst: handoff
    Analyst --> Writer: handoff
    Analyst --> Researcher: needs more
    Writer --> Analyst: clarification
    Writer --> [*]: done
```

### When to Use

- **Complex workflows** - Agents decide next steps
- **Conditional branching** - Different paths for different inputs
- **Conversational UX** - Natural flow between specialists

### Termination in Swarm

Swarms typically use `HandoffTermination`:

```python
from autogen_agentchat.conditions import HandoffTermination

# Create a "termination" target
termination_target = AssistantAgent(
    name="complete",
    model_client=model_client
)

writer = AssistantAgent(
    name="writer",
    model_client=model_client,
    handoffs=[
        Handoff(target="complete", description="Task is complete")
    ]
)

team = Swarm(
    participants=[researcher, analyst, writer, termination_target],
    termination_condition=HandoffTermination(target="complete")
)
```

---

## Termination Conditions

Teams need to know when to stop. AutoGen provides several conditions:

### MaxMessageTermination

Stop after N messages:

```python
from autogen_agentchat.conditions import MaxMessageTermination

condition = MaxMessageTermination(max_messages=10)
```

### TextMentionTermination

Stop when specific text appears:

```python
from autogen_agentchat.conditions import TextMentionTermination

condition = TextMentionTermination(text="TASK_COMPLETE")
```

### HandoffTermination

Stop when handoff to specific target:

```python
from autogen_agentchat.conditions import HandoffTermination

condition = HandoffTermination(target="done")
```

### Combining Conditions

Use logical operators:

```python
from autogen_agentchat.conditions import (
    MaxMessageTermination,
    TextMentionTermination
)

# Stop if EITHER condition met
condition = MaxMessageTermination(10) | TextMentionTermination("DONE")

# Stop if BOTH conditions met (rarely useful)
condition = MaxMessageTermination(5) & SomeOtherCondition()
```

---

## Graph-Based Workflows

For complex, deterministic workflows, use `DiGraphBuilder`:

```python
from autogen_agentchat.teams import DiGraphBuilder

# Create agents
researcher = AssistantAgent(name="researcher", ...)
analyst = AssistantAgent(name="analyst", ...)
writer = AssistantAgent(name="writer", ...)

# Build graph
builder = DiGraphBuilder()
builder.add_node(researcher)
builder.add_node(analyst)
builder.add_node(writer)

# Define edges
builder.add_edge(researcher, analyst)  # research -> analysis
builder.add_edge(analyst, writer)      # analysis -> writing
builder.add_edge(analyst, researcher)  # loop back if needed

# Create team
team = builder.build()
result = await team.run(task="Research and report")
```

### Conditional Edges

```python
def needs_more_research(messages):
    """Check if analyst needs more research."""
    last_msg = messages[-1].content.lower()
    return "need more data" in last_msg

builder.add_conditional_edge(
    analyst,
    condition=needs_more_research,
    true_target=researcher,
    false_target=writer
)
```

---

## Nested Teams

Teams can contain other teams:

```python
# Research team
research_team = RoundRobinGroupChat(
    participants=[researcher, fact_checker],
    termination_condition=MaxMessageTermination(4)
)

# Analysis team
analysis_team = SelectorGroupChat(
    participants=[analyst, statistician],
    model_client=model_client,
    termination_condition=MaxMessageTermination(4)
)

# Outer team coordinates inner teams
from autogen_agentchat.tools import TeamTool

coordinator = AssistantAgent(
    name="coordinator",
    model_client=model_client,
    tools=[
        TeamTool(research_team, name="do_research"),
        TeamTool(analysis_team, name="do_analysis")
    ]
)

outer_team = RoundRobinGroupChat(
    participants=[coordinator],
    termination_condition=MaxMessageTermination(6)
)
```

---

## Choosing the Right Pattern

| Pattern | Best For | Avoid When |
|---------|----------|------------|
| RoundRobin | Fixed pipelines, debugging | Dynamic tasks |
| Selector | Flexible conversations | Cost-sensitive apps |
| Swarm | Complex workflows, conditionals | Simple sequential tasks |
| DiGraph | Deterministic workflows | Exploratory tasks |

### Decision Framework

```mermaid
flowchart TD
    A[Start] --> B{Fixed order?}
    B -->|Yes| C[RoundRobin]
    B -->|No| D{Explicit handoffs?}
    D -->|Yes| E[Swarm]
    D -->|No| F{Deterministic?}
    F -->|Yes| G[DiGraph]
    F -->|No| H[Selector]
```

---

## Example: Complete Research Workflow

Let's build a complete research system:

```python
import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import Swarm
from autogen_agentchat.base import Handoff
from autogen_agentchat.conditions import HandoffTermination, MaxMessageTermination
from autogen_ext.models.openai import OpenAIChatCompletionClient

async def main():
    model_client = OpenAIChatCompletionClient(model="gpt-4o")

    # Researcher with search capabilities
    researcher = AssistantAgent(
        name="researcher",
        model_client=model_client,
        system_message="You are a researcher. Gather information on the topic.",
        tools=[search_tool],
        handoffs=[
            Handoff(target="analyst", description="Send findings for analysis")
        ]
    )

    # Analyst to process findings
    analyst = AssistantAgent(
        name="analyst",
        model_client=model_client,
        system_message="You are an analyst. Analyze the research findings.",
        handoffs=[
            Handoff(target="researcher", description="Need more information"),
            Handoff(target="writer", description="Ready for writing")
        ]
    )

    # Writer to produce output
    writer = AssistantAgent(
        name="writer",
        model_client=model_client,
        system_message="You are a writer. Produce the final report.",
        handoffs=[
            Handoff(target="analyst", description="Need clarification"),
            Handoff(target="complete", description="Report is complete")
        ]
    )

    # Termination agent
    terminator = AssistantAgent(
        name="complete",
        model_client=model_client,
        system_message="Say 'Task complete' when handed off to you."
    )

    # Create swarm
    team = Swarm(
        participants=[researcher, analyst, writer, terminator],
        termination_condition=(
            HandoffTermination(target="complete") |
            MaxMessageTermination(max_messages=20)
        )
    )

    # Run the workflow
    result = await team.run(
        task="Research recent developments in quantum computing and write a 500-word summary"
    )

    # Print final report
    for msg in result.messages:
        if msg.source == "writer":
            print(f"=== Report ===\n{msg.content}")
            break

asyncio.run(main())
```

---

## Performance Considerations

### SelectorGroupChat Overhead

Each selection requires an LLM call. For cost/latency sensitive apps:

```python
# Use a cheaper model for selection
selector_client = OpenAIChatCompletionClient(model="gpt-4o-mini")

team = SelectorGroupChat(
    participants=[...],
    model_client=selector_client  # Cheaper selector
)
```

### Message History Growth

All messages are passed to each agent. For long conversations:

```python
# Limit context per agent
agent = AssistantAgent(
    name="researcher",
    model_client=model_client,
    model_context=BufferedChatCompletionContext(buffer_size=10)
)
```

### Parallel Execution

Teams execute agents sequentially. For parallel work, use tools:

```python
# Agent can call multiple tools in parallel
agent = AssistantAgent(
    name="coordinator",
    model_client=model_client,
    tools=[task1_tool, task2_tool, task3_tool]
)
# Model can request all three, they execute concurrently
```

---

## Key Takeaways

1. **RoundRobin** for fixed pipelines, **Selector** for dynamic, **Swarm** for conditional
2. **Termination conditions** are crucial—combine them with `|` and `&`
3. **Handoffs** give agents explicit control over workflow
4. **Nested teams** enable hierarchical organization
5. **Choose based on task complexity** and observability needs

---

## What's Next

We've covered using built-in components. In the next post, we'll learn how to extend AutoGen—creating custom agents, tools, and integrations for your specific needs.

---

## References

- Source: [`_round_robin_group_chat.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_round_robin_group_chat.py)
- Source: [`_selector_group_chat.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_selector_group_chat.py)
- Source: [`_swarm_group_chat.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_swarm_group_chat.py)
