# AutoGen Terminology Glossary

**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

A comprehensive glossary of AutoGen-specific terms and concepts.

---

## Core Concepts

### Agent
An autonomous entity that can receive messages, process them, and send responses. In AutoGen, agents follow the Actor model—they're isolated units with no shared state.

**Related:** `Agent` protocol, `BaseAgent`, `RoutedAgent`

### AgentId
A unique identifier for an agent instance, consisting of a `type` (string) and `key` (string). Format: `type/key` (e.g., `assistant/default`).

```python
agent_id = AgentId("assistant", "default")
```

### AgentType
The registration name for an agent class in the runtime. Used to create agent instances via factories.

### AgentRuntime
The infrastructure that manages agent lifecycle, message delivery, and subscriptions. Implements the `AgentRuntime` protocol.

**Implementations:** `SingleThreadedAgentRuntime`, gRPC runtime

### Message Context
Metadata about a message being processed, including:
- `sender`: Who sent the message
- `topic_id`: Topic for pub/sub messages
- `is_rpc`: Whether expecting a response
- `cancellation_token`: For async cancellation
- `message_id`: Unique identifier

---

## Messaging Patterns

### Direct Send (RPC)
Point-to-point message delivery where the sender expects a response.

```python
response = await runtime.send_message(message, recipient=agent_id)
```

### Publish/Subscribe
One-to-many message delivery where messages are broadcast to subscribers of a topic.

```python
await runtime.publish_message(message, topic_id=TopicId("news", "default"))
```

### Subscription
A registration that connects an agent to receive certain message types or topic messages.

**Types:**
- `TypeSubscription`: Subscribe by message type
- `TypePrefixSubscription`: Subscribe by type prefix
- `DefaultSubscription`: Default topic subscription

### Topic
A named channel for pub/sub messaging. Consists of `type` and `source`.

```python
topic = TopicId("events", "system")
```

### Handoff
Transfer of control from one agent to another, typically in team contexts. Carries conversation context.

---

## Agent Types

### RoutedAgent
An agent base class that uses decorators to route messages to handler methods.

**Decorators:**
- `@message_handler`: Generic handler
- `@event`: Event-only handler (no response)
- `@rpc`: RPC-only handler (expects response)

### BaseChatAgent
Abstract base for high-level chat agents in autogen-agentchat. Provides `on_messages`, `on_messages_stream`, `run`, `run_stream`.

### AssistantAgent
The most commonly used agent—an LLM-powered assistant with tool use, handoffs, and memory support.

### CodeExecutorAgent
An agent that executes code blocks extracted from messages.

### UserProxyAgent
An agent that prompts for human input during execution.

### SocietyOfMindAgent
An agent that internally runs a team of agents to solve problems.

---

## Teams & Orchestration

### Team
A group of agents working together with an orchestration strategy.

**Protocol:** `Team`

### GroupChat
Base class for team implementations with multiple orchestration patterns.

**Patterns:**
- `RoundRobinGroupChat`: Sequential turn-taking
- `SelectorGroupChat`: LLM selects next speaker
- `Swarm`: Flexible handoff-based coordination
- `MagenticOneGroupChat`: Advanced multi-agent orchestration

### Termination Condition
A condition that determines when a team should stop processing.

**Examples:** `MaxMessageTermination`, `TextMentionTermination`, `HandoffTermination`

### TaskResult
The result of running a task, containing all messages produced and final state.

---

## Tools & Execution

### Tool
A callable capability that agents can use. Implements the `Tool` protocol.

**Implementations:**
- `FunctionTool`: Python function as tool
- `AgentTool`: Agent as a tool
- `TeamTool`: Team as a tool

### Workbench
A dynamic collection of tools that can be modified at runtime.

**Types:**
- `Workbench`: Mutable tool collection
- `StaticStreamWorkbench`: Immutable tool collection

### Code Executor
An abstraction for executing code in various environments.

**Implementations:**
- `LocalCodeExecutor`: Local Python
- `DockerCodeExecutor`: Docker container
- `JupyterCodeExecutor`: Jupyter kernel
- `ACACodeExecutor`: Azure Container Apps

---

## Model Integration

### ChatCompletionClient
Protocol for LLM clients that support chat completion.

**Implementations:**
- `OpenAIChatCompletionClient`
- `AzureOpenAIChatCompletionClient`
- `AnthropicChatCompletionClient`
- `OllamaChatCompletionClient`

### Model Context
Strategy for managing conversation history sent to the model.

**Implementations:**
- `UnboundedChatCompletionContext`: No limit
- `BufferedChatCompletionContext`: Limited message count
- `TokenLimitedChatCompletionContext`: Token budget
- `HeadAndTailChatCompletionContext`: Keep first and last

### LLMMessage
Base type for messages in model context (SystemMessage, UserMessage, AssistantMessage, etc.).

---

## Messages (AgentChat)

### BaseChatMessage
Abstract base for messages exchanged between chat agents.

### TextMessage
A simple text message between agents.

### ToolCallRequestEvent
Event indicating the model wants to call tools.

### ToolCallExecutionEvent
Event with results of tool execution.

### ToolCallSummaryMessage
Summary of tool calls and results.

### HandoffMessage
Message indicating control transfer to another agent.

### StructuredMessage
Message with structured (Pydantic model) content.

### ModelClientStreamingChunkEvent
Event for streaming response chunks.

---

## Configuration & Serialization

### Component
Protocol for configurable, serializable components.

**Methods:**
- `from_config()`: Create from configuration
- `to_config()`: Export configuration
- `dump_component()`: Serialize to dict
- `load_component()`: Deserialize from dict

### ComponentModel
Pydantic model representing component configuration.

### SerializationRegistry
Registry for message serializers (JSON, protobuf).

---

## Runtime Concepts

### InterventionHandler
Handler that can intercept and modify messages before delivery.

**Methods:**
- `on_send()`: Before direct send
- `on_publish()`: Before publish
- `on_response()`: Before response delivery

### DropMessage
Sentinel value indicating a message should be dropped.

### CancellationToken
Token for cooperative cancellation of async operations.

### Envelope
Internal message wrapper containing metadata for delivery.

---

## Observability

### OpenTelemetry
The observability framework used for tracing and metrics.

### TraceHelper
Internal helper for creating OpenTelemetry spans.

### Event Logger
Structured logger for agent events (`autogen_core.events`).

### Message Events
Logged events: `MessageEvent`, `MessageDroppedEvent`, `MessageHandlerExceptionEvent`

---

## Memory

### Memory
Protocol for agent memory systems.

**Implementations:**
- Task-centric memory
- Vector memory (Chroma, Redis)
- Mem0 integration

### MemoryQueryEvent
Event indicating a memory query was performed.

---

## Distributed Systems

### gRPC Runtime
Distributed runtime using gRPC for cross-process/network communication.

### Worker Runtime
A runtime instance that connects to a host for distributed execution.

### Protocol Buffers
Serialization format for gRPC messages (`.proto` files).

---

## Studio & Applications

### AutoGen Studio
No-code GUI for building multi-agent applications.

### MagenticOne
Advanced multi-agent system for complex tasks (web browsing, file handling, code execution).

### AgBench
Benchmarking suite for evaluating agent performance.

---

## Common Abbreviations

| Abbr | Meaning |
|------|---------|
| LLM | Large Language Model |
| RPC | Remote Procedure Call |
| MCP | Model Context Protocol |
| SK | Semantic Kernel |
| RAG | Retrieval Augmented Generation |
| E2E | End-to-End |

---

## Anti-Patterns to Avoid

### Sharing State
Don't share mutable state between agents—use message passing.

### Blocking in Handlers
Don't block the event loop—use async/await.

### Ignoring Cancellation
Always check and respect `CancellationToken`.

### Circular Handoffs
Avoid creating handoff cycles without termination conditions.
