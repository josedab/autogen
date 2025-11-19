# Understanding AutoGen: Architecture and Core Concepts

**Series:** Understanding AutoGen | **Part 1 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- Why AutoGen chose a layered, Actor-based architecture
- The three-layer design: Core, AgentChat, Extensions
- Key abstractions and how they relate
- Trade-offs in the design decisions
- How to think about agent systems

---

## Introduction

If you've tried to build a multi-agent AI system from scratch, you've probably discovered it's harder than it looks. Coordinating multiple LLM calls, managing conversation state, handling tool execution, and ensuring agents communicate properly—it's a lot of moving parts.

AutoGen is Microsoft's answer to this challenge: an open-source framework that provides the infrastructure for multi-agent AI applications. But unlike simpler wrappers around LLM APIs, AutoGen takes a principled architectural approach that's worth understanding deeply.

In this post, we'll explore AutoGen's architecture from the ground up. We won't just describe what exists—we'll explore *why* it's designed this way and what trade-offs were made.

---

## The Problem AutoGen Solves

Before diving into architecture, let's be clear about the problem space. Building multi-agent AI systems requires:

1. **Agent lifecycle management** - Creating, configuring, persisting agents
2. **Message routing** - Getting messages to the right agents
3. **Concurrent execution** - Agents shouldn't block each other
4. **Tool integration** - Agents need to execute code, call APIs, use tools
5. **Conversation management** - Context, history, token limits
6. **Observability** - Understanding what agents are doing

A naive approach might use simple function calls, but that quickly becomes a tangled mess. You need abstractions that scale.

---

## The Layered Architecture

AutoGen is organized into three main layers, each serving a distinct purpose:

```
┌─────────────────────────────────────────┐
│     Applications (Studio, CLI)          │
├─────────────────────────────────────────┤
│     autogen-agentchat                   │  ← High-level, opinionated
│     (Teams, AssistantAgent, Handoffs)   │
├─────────────────────────────────────────┤
│     autogen-ext                         │  ← Implementations
│     (OpenAI, Docker, Playwright)        │
├─────────────────────────────────────────┤
│     autogen-core                        │  ← Foundation
│     (Runtime, Messages, Subscriptions)  │
└─────────────────────────────────────────┘
```

### Why Three Layers?

**autogen-core** provides the foundational abstractions—agents, runtimes, message passing—without any opinions about AI or LLMs. You could theoretically build any actor-based system on it.

**autogen-ext** provides concrete implementations of core interfaces: OpenAI clients, Docker code executors, Playwright web browsing. These are optional—install only what you need.

**autogen-agentchat** is the opinionated high-level API. It knows about LLMs, tools, and multi-agent patterns. This is where most developers start.

This separation matters because:
- You can use high-level APIs without understanding the core
- You can drop to the core when you need control
- Extensions are modular—no bloated dependencies
- Testing is easier with clear boundaries

---

## The Actor Model: Why It Matters

At its heart, AutoGen uses the **Actor model** for agent design. This is a fundamental choice that shapes everything else.

In the Actor model:
- **Agents are isolated** - No shared mutable state
- **Communication is via messages** - Asynchronous message passing
- **Each agent has a mailbox** - Messages are queued and processed

Here's the key insight: **if agents don't share state, they can't have race conditions or deadlocks**. The complexity of concurrent programming is dramatically reduced.

Let's see this in code. The core Agent protocol is surprisingly simple:

```python
# From: python/packages/autogen-core/src/autogen_core/_agent.py
# https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_agent.py

@runtime_checkable
class Agent(Protocol):
    @property
    def metadata(self) -> AgentMetadata: ...

    @property
    def id(self) -> AgentId: ...

    async def on_message(self, message: Any, ctx: MessageContext) -> Any: ...

    async def save_state(self) -> Mapping[str, Any]: ...

    async def load_state(self, state: Mapping[str, Any]) -> None: ...
```

That's it. An agent has an identity, handles messages, and can save/load state. The simplicity is intentional—it's a minimal contract that enables maximum flexibility.

### Trade-off: Complexity vs. Simplicity

The Actor model adds indirection. Instead of calling `agent.do_thing()`, you send a message and wait for a response. For simple use cases, this feels like overkill.

But for systems where you need:
- Multiple agents collaborating
- Agents that might run on different machines
- Clean testing with message interception
- Observability into agent communication

...the Actor model pays dividends.

---

## The Runtime: Orchestrating Everything

The runtime is the engine that makes everything work. It:
- Maintains agent registrations
- Routes messages to agents
- Manages subscriptions
- Handles the message queue

The primary implementation is `SingleThreadedAgentRuntime`:

```python
# From: python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py:149-270
# https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py#L149-L270

class SingleThreadedAgentRuntime(AgentRuntime):
    def __init__(
        self,
        *,
        intervention_handlers: List[InterventionHandler] | None = None,
        tracer_provider: TracerProvider | None = None,
        ignore_unhandled_exceptions: bool = True,
    ) -> None:
        self._message_queue: Queue[...] = Queue()
        self._agent_factories: Dict[str, Callable[[], Agent]] = {}
        self._instantiated_agents: Dict[AgentId, Agent] = {}
        self._subscription_manager = SubscriptionManager()
        # ... initialization
```

Notice what's happening: the runtime manages **factories**, not instances. When a message arrives for an agent that doesn't exist yet, the runtime calls the factory to create it. This lazy instantiation pattern means you can register thousands of potential agents without memory overhead.

### Two Message Patterns

The runtime supports two fundamental patterns:

**1. Direct Send (RPC)**

```python
response = await runtime.send_message(
    message=MyRequest(),
    recipient=AgentId("processor", "default")
)
```

This is synchronous from the caller's perspective—you await a response. Under the hood, it's still async message passing.

**2. Publish/Subscribe**

```python
await runtime.publish_message(
    message=NewsEvent(),
    topic_id=TopicId("news", "default")
)
```

This broadcasts to all subscribers. No response is expected.

---

## Message Routing: The RoutedAgent Pattern

Raw message handling gets tedious. For each message type, you'd need a giant if-else chain. AutoGen provides `RoutedAgent` with decorator-based routing:

```python
# From: python/packages/autogen-core/src/autogen_core/_routed_agent.py:415-458
# https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_routed_agent.py#L415-L458

class MyAgent(RoutedAgent):
    def __init__(self):
        super().__init__("My Agent")

    @event
    async def handle_news(self, message: NewsEvent, ctx: MessageContext) -> None:
        # Handle broadcast events (no response)
        print(f"Got news: {message.headline}")

    @rpc
    async def handle_request(self, message: Request, ctx: MessageContext) -> Response:
        # Handle direct requests (return response)
        return Response(result="processed")

    @message_handler
    async def handle_generic(self, message: Any, ctx: MessageContext) -> Any:
        # Handle anything
        pass
```

The decorators:
- **`@event`**: Expects no response, filters to non-RPC messages
- **`@rpc`**: Expects a response, filters to RPC messages
- **`@message_handler`**: Generic, handles either

This is implemented using type introspection at class initialization:

```python
def _discover_handlers(cls) -> Sequence[MessageHandler]:
    handlers = []
    for attr in dir(cls):
        if callable(getattr(cls, attr, None)):
            handler = getattr(cls, attr)
            if hasattr(handler, "is_message_handler"):
                handlers.append(handler)
    return handlers
```

The system extracts type hints from method signatures to build routing tables. Clean and Pythonic.

---

## Subscriptions: Connecting Agents to Messages

Subscriptions tell the runtime which agents should receive which messages. There are several patterns:

```python
# Subscribe an agent type to a message type
await runtime.add_subscription(
    TypeSubscription(topic_type="news", agent_type="reporter")
)

# Default subscription (DefaultTopicId)
@default_subscription
class MyAgent(RoutedAgent):
    pass
```

The subscription system is decoupled from agents—you can change routing without modifying agent code.

---

## The High-Level API: AgentChat

While you *can* build everything with `RoutedAgent`, most developers want pre-built components. That's `autogen-agentchat`:

```python
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Create an LLM-powered agent
agent = AssistantAgent(
    name="analyst",
    model_client=OpenAIChatCompletionClient(model="gpt-4o"),
    tools=[my_search_tool]
)

# Run it
result = await agent.run(task="Analyze the market trends")
```

Under the hood, `AssistantAgent` uses the core primitives—it manages model context, executes tools, handles streaming—but you don't need to think about message routing.

---

## Architecture Diagram

Here's how all the pieces fit together:

```mermaid
graph TB
    subgraph "Application Layer"
        App[Your Application]
    end

    subgraph "AgentChat Layer"
        AA[AssistantAgent]
        Team[Team/GroupChat]
    end

    subgraph "Core Layer"
        RT[Runtime]
        SM[SubscriptionManager]
        MQ[Message Queue]
    end

    subgraph "Extensions"
        MC[Model Client]
        CE[Code Executor]
        Tools[Tools]
    end

    App --> AA
    App --> Team
    AA --> RT
    Team --> RT
    RT --> SM
    RT --> MQ
    AA --> MC
    AA --> CE
    AA --> Tools
```

---

## Design Trade-offs

Let's be explicit about the trade-offs AutoGen makes:

| Decision | Benefit | Cost |
|----------|---------|------|
| Actor model | Isolation, scalability | Indirection overhead |
| Protocol interfaces | Flexibility, testability | More abstractions to learn |
| Decorator routing | Clean handler code | Runtime type checking |
| Layered packages | Modularity | Multiple imports |
| Async everywhere | Concurrency | Async complexity |

These are reasonable trade-offs for a framework meant to scale from prototypes to production, but they mean AutoGen has a learning curve steeper than simpler LLM wrappers.

---

## When to Drop to Core

Use `autogen-agentchat` when:
- Building standard agent patterns
- You want rapid prototyping
- The pre-built components fit your needs

Drop to `autogen-core` when:
- You need custom message routing logic
- Building infrastructure-level components
- You want maximum control
- Integrating with existing actor systems

---

## Key Takeaways

1. **Layered architecture** separates concerns: foundations, implementations, high-level API
2. **Actor model** provides isolation and scalability at the cost of indirection
3. **The runtime** is the orchestrator—it manages agents, routes messages, handles subscriptions
4. **Decorator-based routing** in `RoutedAgent` makes message handling declarative
5. **Trade-offs are explicit**—AutoGen chose flexibility and scalability over simplicity

---

## What's Next

In the next post, we'll dive deep into `AssistantAgent`—the most commonly used component. We'll trace through exactly how it orchestrates LLM calls, tool execution, and streaming to understand its sophisticated internals.

---

## References

- [AutoGen Documentation](https://microsoft.github.io/autogen/)
- [Actor Model - Wikipedia](https://en.wikipedia.org/wiki/Actor_model)
- Source file: [`_single_threaded_agent_runtime.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py)
- Source file: [`_routed_agent.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_routed_agent.py)
