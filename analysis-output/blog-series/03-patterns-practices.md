# Patterns and Practices in AutoGen

**Series:** Understanding AutoGen | **Part 3 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- Design patterns employed throughout AutoGen
- How to handle errors and build resilient agents
- Testing strategies for agent systems
- Configuration management best practices

---

## Introduction

Now that we understand AutoGen's architecture and the AssistantAgent, let's examine the patterns that make the codebase maintainable and how you can apply them in your own code.

Good patterns aren't just about architecture—they're about making code that's testable, debuggable, and changeable. AutoGen demonstrates several mature patterns worth understanding.

---

## Pattern 1: Protocol-Based Interfaces

AutoGen uses Python protocols extensively rather than abstract base classes:

```python
# From autogen_core/_agent.py
@runtime_checkable
class Agent(Protocol):
    @property
    def metadata(self) -> AgentMetadata: ...

    async def on_message(self, message: Any, ctx: MessageContext) -> Any: ...
```

### Why This Matters

1. **Duck typing preserved** - Any class with matching methods works
2. **No inheritance required** - Easier to compose
3. **Runtime checking** - `isinstance(obj, Agent)` works
4. **Static type checking** - Pyright/MyPy verify conformance

### When to Use

Use protocols when you care about *capability*, not *identity*. AutoGen's `ChatCompletionClient` protocol means any LLM client with the right interface works—OpenAI, Anthropic, Ollama, or your custom implementation.

```python
from autogen_core.models import ChatCompletionClient

def process_with_llm(client: ChatCompletionClient, messages: list):
    # Works with any conforming client
    return await client.create(messages=messages)
```

---

## Pattern 2: Decorator-Based Routing

The `@message_handler`, `@event`, and `@rpc` decorators provide declarative message routing:

```python
class MyAgent(RoutedAgent):
    @rpc
    async def handle_query(self, message: Query, ctx: MessageContext) -> Response:
        return Response(answer=f"Answer to {message.question}")

    @event
    async def handle_notification(self, message: Notification, ctx: MessageContext) -> None:
        self.log(message.content)
```

### How It Works

At class initialization, `RoutedAgent._discover_handlers()` introspects the class:

```python
@classmethod
def _discover_handlers(cls) -> Sequence[MessageHandler]:
    handlers = []
    for attr in dir(cls):
        handler = getattr(cls, attr)
        if hasattr(handler, "is_message_handler"):
            handlers.append(handler)
    return handlers
```

The decorators attach metadata (`target_types`, `produces_types`, `is_message_handler`) to functions.

### Benefits

- **Self-documenting** - Message types are explicit in signatures
- **Type-safe** - Pyright verifies handler signatures
- **Composable** - Add handlers by adding methods
- **Conditional routing** - Use `match` parameter for fine-grained control

```python
@rpc(match=lambda msg, ctx: msg.priority == "high")
async def handle_high_priority(self, message: Task, ctx: MessageContext) -> Result:
    # Only handles high-priority tasks
    pass
```

---

## Pattern 3: Component Configuration

All AutoGen components support serialization via Pydantic:

```python
# Create an agent
agent = AssistantAgent(
    name="assistant",
    model_client=OpenAIChatCompletionClient(model="gpt-4o"),
    tools=[search_tool]
)

# Export configuration
config = agent.dump_component()
# Save to file
with open("agent_config.yaml", "w") as f:
    yaml.dump(config, f)

# Load later
loaded_agent = AssistantAgent.load_component(config)
```

### Implementation

The `Component` protocol defines:

```python
class Component(Protocol[ConfigT]):
    component_type: ClassVar[str]
    component_config_schema: ClassVar[type[BaseModel]]

    @classmethod
    def load_component(cls, config: Mapping[str, Any]) -> Self: ...

    def dump_component(self) -> Mapping[str, Any]: ...
```

### Benefits

- **Version control** agent configurations
- **Share** configurations across teams
- **A/B testing** different configurations
- **Reproducibility** for experiments

---

## Error Handling Patterns

### Structured Exceptions

AutoGen defines specific exceptions for different failure modes:

```python
from autogen_core.exceptions import (
    CantHandleException,  # Agent can't handle message type
    MessageDroppedException,  # Message was dropped by intervention
)
```

### Tool Error Propagation

Tools can fail gracefully:

```python
def risky_tool(x: int) -> str:
    try:
        result = external_api_call(x)
        return result
    except APIError as e:
        # Return error as string - model can react
        return f"Error: {e.message}"
```

The tool result includes `is_error` flag:

```python
FunctionExecutionResult(
    call_id=call_id,
    content="Error: API rate limited",
    is_error=True
)
```

The model sees this and can retry or try a different approach.

### Cancellation Propagation

Always respect cancellation tokens:

```python
async def long_running_tool(token: CancellationToken) -> str:
    for i in range(100):
        if token.is_cancelled():
            raise CancelledError()
        await do_step(i)
    return "done"
```

---

## Testing Strategies

### Unit Testing with Mock Clients

Use the `ReplayChatCompletionClient` for deterministic tests:

```python
from autogen_ext.models.replay import ReplayChatCompletionClient

# Define expected responses
client = ReplayChatCompletionClient(
    responses=[
        CreateResult(
            content="The capital of France is Paris.",
            finish_reason="stop"
        )
    ]
)

agent = AssistantAgent(name="test", model_client=client)
result = await agent.run(task="What is the capital of France?")

assert "Paris" in result.messages[-1].content
```

### Testing Message Routing

Test `RoutedAgent` handlers directly:

```python
import pytest

class TestMyAgent:
    @pytest.fixture
    def agent(self):
        return MyAgent()

    @pytest.mark.asyncio
    async def test_handles_query(self, agent):
        ctx = MessageContext(
            sender=AgentId("test", "default"),
            topic_id=None,
            is_rpc=True,
            cancellation_token=CancellationToken()
        )

        response = await agent.handle_query(
            Query(question="test?"),
            ctx
        )

        assert response.answer == "Answer to test?"
```

### Integration Testing with Runtime

Test full message flow:

```python
@pytest.mark.asyncio
async def test_agent_communication():
    runtime = SingleThreadedAgentRuntime()

    # Register agents
    await AgentA.register(runtime, "agent_a", lambda: AgentA())
    await AgentB.register(runtime, "agent_b", lambda: AgentB())

    runtime.start()

    # Send message and verify response
    response = await runtime.send_message(
        Request(data="test"),
        recipient=AgentId("agent_a", "default")
    )

    assert response.result == "processed"

    await runtime.stop()
```

### Testing with Intervention

Use intervention handlers to inspect messages:

```python
class MessageCapture(InterventionHandler):
    def __init__(self):
        self.messages = []

    async def on_send(self, message, message_context, recipient):
        self.messages.append((message, recipient))
        return message

# Use in test
capture = MessageCapture()
runtime = SingleThreadedAgentRuntime(intervention_handlers=[capture])

# ... run test ...

assert len(capture.messages) == 3
```

---

## Configuration Best Practices

### Environment-Based Config

```python
import os
from pydantic import BaseSettings

class AgentConfig(BaseSettings):
    model_name: str = "gpt-4o"
    api_key: str

    class Config:
        env_prefix = "AUTOGEN_"

# Use: AUTOGEN_MODEL_NAME=gpt-4o-mini
config = AgentConfig()
client = OpenAIChatCompletionClient(
    model=config.model_name,
    api_key=config.api_key
)
```

### YAML Configuration Files

```yaml
# agent_config.yaml
name: research_assistant
model_client:
  provider: autogen_ext.models.openai.OpenAIChatCompletionClient
  config:
    model: gpt-4o
    temperature: 0.7
tools:
  - provider: my_package.tools.SearchTool
    config:
      max_results: 10
system_message: |
  You are a research assistant...
```

### Configuration Composition

Build complex configs from simpler ones:

```python
# base_agent.yaml
base: &base
  model_client:
    provider: openai
    model: gpt-4o
  reflect_on_tool_use: true

# researcher.yaml
<<: *base
name: researcher
tools:
  - search_tool
  - summarize_tool

# analyst.yaml
<<: *base
name: analyst
output_content_type: AnalysisResult
```

---

## Observability Patterns

### Structured Logging

AutoGen uses structured event logging:

```python
import logging

event_logger = logging.getLogger("autogen_core.events")

# Configure handler for structured output
handler = logging.StreamHandler()
handler.setFormatter(
    logging.Formatter('%(asctime)s - %(message)s')
)
event_logger.addHandler(handler)
event_logger.setLevel(logging.INFO)
```

Events include:
- `MessageEvent` - Message send/receive
- `MessageDroppedEvent` - Dropped by intervention
- `MessageHandlerExceptionEvent` - Handler errors

### OpenTelemetry Integration

AutoGen traces all message operations:

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

# Configure tracing
provider = TracerProvider()
trace.set_tracer_provider(provider)

# Runtime automatically creates spans
runtime = SingleThreadedAgentRuntime(
    tracer_provider=provider
)
```

Spans are created for:
- `create` - Message creation
- `send` / `publish` - Message dispatch
- `process` - Message handling
- `intercept` - Intervention

---

## Anti-Patterns to Avoid

### 1. Shared Mutable State

```python
# BAD - agents share state
class BadAgent(RoutedAgent):
    shared_data = []  # Class variable!

    @rpc
    async def handle(self, message, ctx):
        self.shared_data.append(message)  # Race condition!
```

```python
# GOOD - instance state
class GoodAgent(RoutedAgent):
    def __init__(self):
        super().__init__("good")
        self._data = []  # Instance variable

    @rpc
    async def handle(self, message, ctx):
        self._data.append(message)  # Safe
```

### 2. Blocking in Handlers

```python
# BAD - blocks event loop
@rpc
async def handle(self, message, ctx):
    time.sleep(5)  # Blocks!
    return Response()

# GOOD - use async
@rpc
async def handle(self, message, ctx):
    await asyncio.sleep(5)  # Non-blocking
    return Response()
```

### 3. Ignoring Cancellation

```python
# BAD - ignores cancellation
@rpc
async def handle(self, message, ctx):
    for i in range(1000):
        await slow_operation()  # Runs even if cancelled
    return Response()

# GOOD - check cancellation
@rpc
async def handle(self, message, ctx):
    for i in range(1000):
        ctx.cancellation_token.throw_if_cancelled()
        await slow_operation()
    return Response()
```

### 4. Over-Engineering Message Types

```python
# BAD - too many message types
class Query1(BaseModel): pass
class Query2(BaseModel): pass
class Query3(BaseModel): pass  # ... for each variation

# GOOD - parameterized messages
class Query(BaseModel):
    query_type: Literal["search", "analyze", "summarize"]
    content: str
```

---

## Key Takeaways

1. **Protocols over inheritance** - More flexible, better for testing
2. **Decorator routing** - Declarative, type-safe message handling
3. **Component configuration** - Version control your agent configs
4. **Structured errors** - Tools return error strings, not exceptions
5. **Mock clients for testing** - `ReplayChatCompletionClient` is your friend
6. **Observe everything** - Use structured logging and tracing

---

## What's Next

Now that we understand patterns for individual agents, let's explore how to orchestrate multiple agents together. The next post covers teams, handoffs, and multi-agent coordination patterns.

---

## References

- [Protocol-based design in Python](https://peps.python.org/pep-0544/)
- Source: [`_routed_agent.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_routed_agent.py)
- Source: [`_component_config.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_component_config.py)
