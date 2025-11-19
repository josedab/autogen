# Deep Dive: AssistantAgent

**Series:** Understanding AutoGen | **Part 2 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- How AssistantAgent orchestrates LLM calls, tools, and memory
- The complete tool execution flow
- Streaming and structured output patterns
- State management and context strategies
- Real code examples you can run

---

## Introduction

In the previous post, we explored AutoGen's architecture. Now we're going deep into the most important component you'll actually use: `AssistantAgent`.

This is where the rubber meets the road. AssistantAgent is a ~2,000 line class that orchestrates LLM calls, tool execution, memory queries, streaming responses, structured output, and handoffs. It's sophisticated machinery, and understanding it will make you much more effective with AutoGen.

We'll trace through its internals, see exactly what happens when you call `run()`, and learn how to configure it for different use cases.

---

## AssistantAgent at a Glance

At its simplest, AssistantAgent is an LLM-powered agent:

```python
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient

agent = AssistantAgent(
    name="assistant",
    model_client=OpenAIChatCompletionClient(model="gpt-4o"),
    description="A helpful AI assistant"
)

result = await agent.run(task="What is the capital of France?")
print(result.messages[-1].content)  # "Paris"
```

But it can do much more:
- Execute tools
- Stream responses token-by-token
- Return structured (Pydantic) output
- Hand off to other agents
- Query memory stores
- Manage conversation context

Let's see how.

---

## The Processing Flow

When you call `agent.run(task)` or `agent.on_messages(messages)`, here's what happens:

```mermaid
flowchart TD
    A[Receive Messages] --> B[Query Memory]
    B --> C[Build LLM Context]
    C --> D[Call Model Client]
    D --> E{Tool Calls?}
    E -->|Yes| F[Execute Tools]
    F --> G{Max Iterations?}
    G -->|No| D
    G -->|Yes| H[Return Result]
    E -->|No| I{Handoff?}
    I -->|Yes| J[Return HandoffMessage]
    I -->|No| H
```

Let's trace through each step.

### Step 1: Receiving Messages

The entry point is `on_messages_stream`, which all other methods call:

```python
# From: python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py
# https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py

async def on_messages_stream(
    self,
    messages: Sequence[BaseChatMessage],
    cancellation_token: CancellationToken
) -> AsyncGenerator[BaseAgentEvent | BaseChatMessage | Response, None]:
    # Add incoming messages to context
    for msg in messages:
        if isinstance(msg, TextMessage | MultiModalMessage | ...):
            await self._model_context.add_message(
                UserMessage(content=msg.content, source=msg.source)
            )
```

Messages are converted to `LLMMessage` types and added to the model context. This is important: **the agent maintains state between calls**. Don't pass the full conversation history each time—just new messages.

### Step 2: Memory Query

If memory stores are configured, the agent queries them:

```python
# Query each memory store
for memory in self._memory:
    query_result = await memory.query(messages, cancellation_token)
    for result in query_result.results:
        memory_context.append(result)

# Add to context
if memory_context:
    yield MemoryQueryEvent(content=memory_context, source=self.name)
```

Memory results are added to the context before the LLM call. This enables RAG patterns without explicit retrieval code.

### Step 3: Building LLM Context

Here's where the model context strategy matters:

```python
# Get messages from context with any limits applied
llm_messages = await self._model_context.get_messages()

# Prepend system message if configured
if self._system_messages:
    llm_messages = self._system_messages + llm_messages
```

The `model_context` can be:
- `UnboundedChatCompletionContext` - No limits
- `BufferedChatCompletionContext` - Last N messages
- `TokenLimitedChatCompletionContext` - Token budget

This is how you handle context window limits.

### Step 4: Calling the Model

The actual LLM call:

```python
result = await self._model_client.create(
    messages=llm_messages,
    tools=self._tools + self._handoff_tools,
    extra_create_args={...},
    cancellation_token=cancellation_token
)
```

Note that tools and handoffs are passed together—from the model's perspective, handoffs are just tools with specific schemas.

### Step 5: Tool Execution

If the model returns tool calls:

```python
for tool_call in result.content:
    if isinstance(tool_call, FunctionCall):
        # Find the tool
        tool = self._tools_by_name[tool_call.name]

        # Execute it
        exec_result = await tool.run_json(
            json.loads(tool_call.arguments),
            cancellation_token
        )

        # Collect results
        results.append(FunctionExecutionResult(
            call_id=tool_call.id,
            content=str(exec_result)
        ))
```

Tools are executed concurrently using `asyncio.gather` if there are multiple calls. Results are then fed back into the model context for reflection (if enabled) or returned directly.

---

## Configuration Deep Dive

Let's explore key configuration options with practical examples.

### Basic Tool Use

```python
from autogen_core.tools import FunctionTool

def search_web(query: str) -> str:
    """Search the web for information."""
    # Implementation here
    return f"Results for: {query}"

agent = AssistantAgent(
    name="researcher",
    model_client=model_client,
    tools=[FunctionTool(search_web, description="Search the web")]
)
```

By default, when tools are called, the results are returned directly as a `ToolCallSummaryMessage`. The model doesn't "see" the results—they go straight to you.

### Reflecting on Tool Results

To have the model interpret tool results:

```python
agent = AssistantAgent(
    name="researcher",
    model_client=model_client,
    tools=[search_tool],
    reflect_on_tool_use=True  # Model sees results and responds
)
```

Now the model will make a second inference after tool execution to provide a natural language response based on the results.

### Structured Output

For type-safe responses:

```python
from pydantic import BaseModel

class AnalysisResult(BaseModel):
    summary: str
    confidence: float
    key_points: list[str]

agent = AssistantAgent(
    name="analyst",
    model_client=model_client,
    output_content_type=AnalysisResult
)

result = await agent.run(task="Analyze the latest earnings report")
# result.messages[-1] is a StructuredMessage with content: AnalysisResult
```

This uses the model client's structured output capabilities (like OpenAI's `response_format`).

### Streaming Responses

```python
agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_client_stream=True
)

async for event in agent.run_stream(task="Write a poem"):
    if isinstance(event, ModelClientStreamingChunkEvent):
        print(event.content, end="", flush=True)
```

With streaming enabled, you get `ModelClientStreamingChunkEvent` messages as the model generates tokens.

### Context Management

Limit context to avoid token limits:

```python
from autogen_core.model_context import BufferedChatCompletionContext

agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_context=BufferedChatCompletionContext(buffer_size=10)
    # Only last 10 messages sent to model
)
```

Or use token-based limits:

```python
from autogen_core.model_context import TokenLimitedChatCompletionContext

agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_context=TokenLimitedChatCompletionContext(
        model_context=UnboundedChatCompletionContext(),
        token_limit=4000
    )
)
```

### Multiple Tool Iterations

Allow the agent to call tools multiple times:

```python
agent = AssistantAgent(
    name="researcher",
    model_client=model_client,
    tools=[search_tool, calculator_tool],
    max_tool_iterations=5,  # Up to 5 rounds of tool use
    reflect_on_tool_use=True
)
```

The agent will keep calling tools until either:
- The model returns text (no tool calls)
- Max iterations reached

### Handoffs

Enable agent-to-agent transfers:

```python
from autogen_agentchat.base import Handoff

agent = AssistantAgent(
    name="router",
    model_client=model_client,
    handoffs=[
        Handoff(target="specialist", description="Transfer to domain expert"),
        "general_assistant"  # Simple string also works
    ]
)
```

When the model "calls" the handoff tool, a `HandoffMessage` is returned. In a team context, this triggers the transfer.

---

## State Management

AssistantAgent maintains state that persists across calls:

```python
# Save state
state = await agent.save_state()
# Returns: {"type": "AssistantAgentState", "model_context": [...], ...}

# Load state later
new_agent = AssistantAgent(name="assistant", model_client=model_client)
await new_agent.load_state(state)
```

This enables:
- Conversation persistence
- Agent checkpointing
- Transfer between processes

The state includes the model context (conversation history), so the agent remembers previous interactions.

### Reset

To clear state:

```python
await agent.reset()
```

This clears the model context back to its initial state.

---

## Error Handling

AssistantAgent handles several error cases:

### Tool Execution Errors

If a tool raises an exception:

```python
def failing_tool(x: int) -> str:
    raise ValueError("Something went wrong")

# The error is captured and returned to the model
# FunctionExecutionResult(content="Error: Something went wrong", is_error=True)
```

The model sees the error and can react appropriately.

### Cancellation

All async operations respect the cancellation token:

```python
token = CancellationToken()

# Later...
token.cancel()

# The agent will stop processing and raise CancelledError
```

---

## Performance Considerations

### Parallel Tool Calls

By default, if the model requests multiple tools, they execute in parallel:

```python
# Model requests: search("topic A"), search("topic B"), calculate(...)
# All three execute concurrently via asyncio.gather
```

To disable (for tools with side effects):

```python
model_client = OpenAIChatCompletionClient(
    model="gpt-4o",
    parallel_tool_calls=False  # Sequential execution
)
```

### Streaming for Responsiveness

For chat applications, streaming significantly improves perceived latency:

```python
agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_client_stream=True
)

# User sees response building token-by-token
# Much better UX than waiting for complete response
```

### Memory Efficiency

The context management strategies prevent unbounded memory growth:

```python
# For long conversations, use bounded context
context = BufferedChatCompletionContext(buffer_size=20)
```

---

## Complete Example: Research Assistant

Let's put it all together:

```python
import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_core.tools import FunctionTool
from autogen_core.model_context import BufferedChatCompletionContext
from pydantic import BaseModel

# Define structured output
class ResearchReport(BaseModel):
    title: str
    summary: str
    key_findings: list[str]
    confidence_score: float

# Define tools
def search_papers(topic: str, max_results: int = 5) -> str:
    """Search academic papers on a topic."""
    return f"Found {max_results} papers on {topic}: [paper1, paper2, ...]"

def summarize_text(text: str) -> str:
    """Summarize a long text."""
    return f"Summary: {text[:100]}..."

# Create agent
agent = AssistantAgent(
    name="researcher",
    model_client=OpenAIChatCompletionClient(model="gpt-4o"),
    tools=[
        FunctionTool(search_papers, description="Search academic papers"),
        FunctionTool(summarize_text, description="Summarize text")
    ],
    model_context=BufferedChatCompletionContext(buffer_size=20),
    system_message=(
        "You are a research assistant. Use tools to gather information, "
        "then provide a structured report."
    ),
    reflect_on_tool_use=True,
    max_tool_iterations=3,
    output_content_type=ResearchReport
)

async def main():
    result = await agent.run(
        task="Research recent advances in quantum computing error correction"
    )

    # Get the structured report
    report = result.messages[-1].content
    print(f"Title: {report.title}")
    print(f"Summary: {report.summary}")
    print(f"Confidence: {report.confidence_score}")

asyncio.run(main())
```

---

## Key Takeaways

1. **AssistantAgent orchestrates** LLM calls, tools, memory, and state in a coherent flow
2. **Tool execution** can be direct (results returned) or reflective (model interprets results)
3. **Context management** is crucial for long conversations—use bounded contexts
4. **Streaming** improves UX for chat applications
5. **State persists** between calls—pass only new messages, not full history
6. **Structured output** gives you type-safe responses

---

## What's Next

We've seen how AssistantAgent works in isolation. In the next post, we'll explore the patterns and practices that make AutoGen code maintainable: testing strategies, error handling patterns, and configuration management.

---

## References

- Source: [`_assistant_agent.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py)
- [Model Context strategies](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/model_context)
- [Tool implementation](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/tools)
