# Extending and Integrating AutoGen

**Series:** Understanding AutoGen | **Part 5 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- Creating custom agents with RoutedAgent
- Building tools for agents to use
- Integrating with external systems
- Using the extension architecture

---

## Introduction

AutoGen's pre-built components handle common cases, but real applications often need custom behavior. Maybe you need an agent that integrates with your company's internal APIs, or a tool that queries your specific database.

This post covers how to extend AutoGen—creating custom agents from scratch, building tools, and integrating with external systems.

---

## Creating Custom Agents

### Method 1: Subclass BaseChatAgent

For high-level chat agents:

```python
from autogen_agentchat.agents import BaseChatAgent
from autogen_agentchat.base import Response
from autogen_agentchat.messages import TextMessage, BaseChatMessage
from autogen_core import CancellationToken

class DatabaseAgent(BaseChatAgent):
    """An agent that queries a database."""

    def __init__(self, name: str, db_connection):
        super().__init__(name, description="Database query agent")
        self._db = db_connection

    @property
    def produced_message_types(self):
        return [TextMessage]

    async def on_messages(
        self,
        messages: Sequence[BaseChatMessage],
        cancellation_token: CancellationToken
    ) -> Response:
        # Get the last message as the query
        query = messages[-1].content

        # Execute query
        results = await self._db.execute(query)

        # Return response
        return Response(
            chat_message=TextMessage(
                content=f"Query results: {results}",
                source=self.name
            )
        )

    async def on_messages_stream(self, messages, cancellation_token):
        # For streaming support
        response = await self.on_messages(messages, cancellation_token)
        yield response
```

### Method 2: Subclass RoutedAgent

For lower-level control with message routing:

```python
from autogen_core import RoutedAgent, message_handler, MessageContext
from dataclasses import dataclass

@dataclass
class QueryMessage:
    sql: str

@dataclass
class ResultMessage:
    data: list
    row_count: int

class DatabaseRoutedAgent(RoutedAgent):
    def __init__(self, db_connection):
        super().__init__("Database Agent")
        self._db = db_connection

    @message_handler
    async def handle_query(
        self,
        message: QueryMessage,
        ctx: MessageContext
    ) -> ResultMessage:
        results = await self._db.execute(message.sql)
        return ResultMessage(
            data=results,
            row_count=len(results)
        )
```

### Method 3: Closure Agent

For simple, one-off agents:

```python
from autogen_core import ClosureAgent

async def echo_handler(message, ctx):
    return f"Echo: {message.content}"

# Register as closure
await ClosureAgent.register(
    runtime,
    "echo",
    echo_handler,
    description="Echoes messages back"
)
```

---

## Building Tools

Tools are functions that agents can call. AutoGen provides several ways to create them.

### FunctionTool (Simplest)

Wrap any Python function:

```python
from autogen_core.tools import FunctionTool

def search_database(query: str, limit: int = 10) -> str:
    """Search the database for matching records.

    Args:
        query: Search query string
        limit: Maximum number of results

    Returns:
        JSON string of matching records
    """
    results = db.search(query, limit=limit)
    return json.dumps(results)

search_tool = FunctionTool(
    search_database,
    description="Search the database"
)
```

The tool automatically:
- Extracts parameter schema from type hints
- Uses docstring for description
- Handles serialization

### Async Tools

Tools can be async:

```python
async def fetch_webpage(url: str) -> str:
    """Fetch content from a webpage."""
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            return await response.text()

fetch_tool = FunctionTool(fetch_webpage)
```

### Tools with Context

Access cancellation and context:

```python
from autogen_core import CancellationToken

async def long_operation(
    data: str,
    cancellation_token: CancellationToken
) -> str:
    """A long-running operation that respects cancellation."""
    for i in range(100):
        cancellation_token.throw_if_cancelled()
        await process_chunk(data[i])
    return "Complete"

tool = FunctionTool(long_operation)
```

### Custom Tool Class

For complex tools, subclass `BaseTool`:

```python
from autogen_core.tools import BaseTool
from pydantic import BaseModel

class WeatherInput(BaseModel):
    city: str
    units: str = "celsius"

class WeatherOutput(BaseModel):
    temperature: float
    conditions: str

class WeatherTool(BaseTool[WeatherInput, WeatherOutput]):
    def __init__(self, api_key: str):
        super().__init__(
            name="get_weather",
            description="Get current weather for a city",
            args_type=WeatherInput,
            return_type=WeatherOutput
        )
        self._api_key = api_key

    async def run(
        self,
        args: WeatherInput,
        cancellation_token: CancellationToken
    ) -> WeatherOutput:
        # Call weather API
        data = await self._fetch_weather(args.city, args.units)
        return WeatherOutput(
            temperature=data["temp"],
            conditions=data["conditions"]
        )
```

---

## Integrating External Systems

### Database Integration

```python
import asyncpg

class DatabaseAgent(BaseChatAgent):
    def __init__(self, name: str, connection_string: str):
        super().__init__(name, description="Database agent")
        self._conn_string = connection_string
        self._pool = None

    async def _ensure_pool(self):
        if self._pool is None:
            self._pool = await asyncpg.create_pool(self._conn_string)

    async def on_messages(self, messages, cancellation_token):
        await self._ensure_pool()

        query = messages[-1].content
        async with self._pool.acquire() as conn:
            results = await conn.fetch(query)

        return Response(
            chat_message=TextMessage(
                content=str(results),
                source=self.name
            )
        )

    async def close(self):
        if self._pool:
            await self._pool.close()
```

### REST API Integration

```python
import httpx

def create_api_tool(base_url: str, api_key: str):
    """Create a tool that calls a REST API."""

    async def call_api(
        endpoint: str,
        method: str = "GET",
        data: dict = None
    ) -> str:
        """Call the external API.

        Args:
            endpoint: API endpoint path
            method: HTTP method
            data: Request body data

        Returns:
            API response as JSON string
        """
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method,
                f"{base_url}/{endpoint}",
                json=data,
                headers={"Authorization": f"Bearer {api_key}"}
            )
            return response.text

    return FunctionTool(call_api, description="Call external API")
```

### Message Queue Integration

```python
import aio_pika

class MessageQueueAgent(RoutedAgent):
    def __init__(self, amqp_url: str, queue_name: str):
        super().__init__("Message Queue Agent")
        self._amqp_url = amqp_url
        self._queue_name = queue_name

    async def _connect(self):
        self._connection = await aio_pika.connect_robust(self._amqp_url)
        self._channel = await self._connection.channel()
        self._queue = await self._channel.declare_queue(self._queue_name)

    @message_handler
    async def handle_publish(
        self,
        message: PublishMessage,
        ctx: MessageContext
    ) -> None:
        await self._channel.default_exchange.publish(
            aio_pika.Message(body=message.body.encode()),
            routing_key=self._queue_name
        )
```

---

## Custom Model Clients

Implement your own LLM provider:

```python
from autogen_core.models import (
    ChatCompletionClient,
    CreateResult,
    LLMMessage,
    SystemMessage,
    UserMessage,
    AssistantMessage
)

class MyCustomClient(ChatCompletionClient):
    def __init__(self, api_key: str):
        self._api_key = api_key

    @property
    def model_info(self):
        return ModelInfo(
            vision=False,
            function_calling=True,
            json_output=True
        )

    async def create(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool] = [],
        json_output: bool = False,
        extra_create_args: Mapping[str, Any] = {},
        cancellation_token: CancellationToken | None = None
    ) -> CreateResult:
        # Call your custom LLM
        response = await self._call_my_llm(messages, tools)

        return CreateResult(
            content=response.text,
            finish_reason="stop",
            usage=RequestUsage(
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens
            )
        )

    async def create_stream(self, ...):
        # Implement streaming
        pass

    def count_tokens(self, messages, tools=[]):
        # Implement token counting
        pass
```

---

## Using Memory Systems

Integrate with memory stores:

```python
from autogen_core.memory import Memory, MemoryContent, MemoryQueryResult
from chromadb import Client

class ChromaMemory(Memory):
    def __init__(self, collection_name: str):
        self._client = Client()
        self._collection = self._client.get_or_create_collection(collection_name)

    async def add(
        self,
        content: MemoryContent,
        cancellation_token: CancellationToken
    ) -> None:
        self._collection.add(
            documents=[content.content],
            metadatas=[content.metadata],
            ids=[content.id]
        )

    async def query(
        self,
        query: str | Sequence[BaseChatMessage],
        cancellation_token: CancellationToken
    ) -> MemoryQueryResult:
        # Convert messages to query string
        if isinstance(query, str):
            query_str = query
        else:
            query_str = query[-1].content

        results = self._collection.query(
            query_texts=[query_str],
            n_results=5
        )

        return MemoryQueryResult(
            results=[
                MemoryContent(content=doc)
                for doc in results["documents"][0]
            ]
        )

# Use with agent
agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    memory=[ChromaMemory("my_knowledge")]
)
```

---

## Intervention Handlers

Intercept and modify messages:

```python
from autogen_core import InterventionHandler, DropMessage

class ContentFilterHandler(InterventionHandler):
    """Filter inappropriate content."""

    async def on_send(self, message, message_context, recipient):
        if self._contains_inappropriate(message):
            return DropMessage()  # Drop the message
        return message  # Pass through

    async def on_publish(self, message, message_context):
        # Same for published messages
        return message

    async def on_response(self, message, sender, recipient):
        # Filter responses too
        return message

    def _contains_inappropriate(self, message):
        # Your filtering logic
        return False

# Use with runtime
runtime = SingleThreadedAgentRuntime(
    intervention_handlers=[ContentFilterHandler()]
)
```

### Logging Handler

```python
class LoggingHandler(InterventionHandler):
    async def on_send(self, message, message_context, recipient):
        logger.info(f"Send: {message} -> {recipient}")
        return message

    async def on_response(self, message, sender, recipient):
        logger.info(f"Response: {sender} -> {recipient}: {message}")
        return message
```

---

## Complete Integration Example

Let's build a complete customer service agent:

```python
import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import Swarm
from autogen_agentchat.base import Handoff
from autogen_core.tools import FunctionTool
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Database tool
async def lookup_customer(customer_id: str) -> str:
    """Look up customer information."""
    # Simulated database lookup
    return f"Customer {customer_id}: Premium tier, Active since 2020"

async def get_order_status(order_id: str) -> str:
    """Get status of an order."""
    return f"Order {order_id}: Shipped, ETA 2 days"

async def create_ticket(
    customer_id: str,
    issue: str,
    priority: str = "normal"
) -> str:
    """Create a support ticket."""
    return f"Ticket created: #{hash(issue) % 10000}"

async def main():
    model_client = OpenAIChatCompletionClient(model="gpt-4o")

    # Triage agent
    triage = AssistantAgent(
        name="triage",
        model_client=model_client,
        tools=[FunctionTool(lookup_customer)],
        system_message="You are a triage agent. Identify the customer and their issue, then route appropriately.",
        handoffs=[
            Handoff(target="orders", description="Order-related issues"),
            Handoff(target="technical", description="Technical issues"),
            Handoff(target="billing", description="Billing issues")
        ]
    )

    # Orders agent
    orders = AssistantAgent(
        name="orders",
        model_client=model_client,
        tools=[
            FunctionTool(get_order_status),
            FunctionTool(create_ticket)
        ],
        system_message="You handle order-related inquiries.",
        handoffs=[
            Handoff(target="triage", description="Not an order issue"),
            Handoff(target="complete", description="Issue resolved")
        ]
    )

    # Technical support agent
    technical = AssistantAgent(
        name="technical",
        model_client=model_client,
        tools=[FunctionTool(create_ticket)],
        system_message="You handle technical issues.",
        handoffs=[
            Handoff(target="complete", description="Issue resolved")
        ]
    )

    # Billing agent
    billing = AssistantAgent(
        name="billing",
        model_client=model_client,
        tools=[FunctionTool(create_ticket)],
        system_message="You handle billing inquiries.",
        handoffs=[
            Handoff(target="complete", description="Issue resolved")
        ]
    )

    # Completion agent
    complete = AssistantAgent(
        name="complete",
        model_client=model_client,
        system_message="Provide a summary of how the issue was resolved."
    )

    # Create team
    team = Swarm(
        participants=[triage, orders, technical, billing, complete],
        termination_condition=HandoffTermination(target="complete")
    )

    # Run
    result = await team.run(
        task="Hi, I'm customer C123 and my order O456 hasn't arrived yet"
    )

    for msg in result.messages:
        print(f"{msg.source}: {msg.content}\n")

asyncio.run(main())
```

---

## Key Takeaways

1. **BaseChatAgent** for high-level chat agents, **RoutedAgent** for message-level control
2. **FunctionTool** wraps any Python function as a tool
3. **Custom tools** can have complex state and async operations
4. **Intervention handlers** intercept all message traffic
5. **Memory integration** enables RAG patterns
6. **Protocols enable** custom model clients

---

## What's Next

We've covered building custom components. The final post explores performance optimization, observability, and production deployment strategies.

---

## References

- Source: [`_base_chat_agent.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-agentchat/src/autogen_agentchat/agents/_base_chat_agent.py)
- Source: [`tools/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/tools)
- Source: [`memory/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/memory)
