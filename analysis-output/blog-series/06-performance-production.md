# Performance and Production Deployment

**Series:** Understanding AutoGen | **Part 6 of 6**
**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What You'll Learn

- Performance characteristics of AutoGen
- Observability with OpenTelemetry
- Deployment options and considerations
- Scaling strategies for production

---

## Introduction

You've built agents, teams, and integrations. Now it's time to run them in production. This final post covers performance tuning, observability, deployment patterns, and scaling strategies.

Production readiness isn't just about functionality—it's about reliability, cost control, and operational visibility.

---

## Performance Characteristics

### Single-Threaded Runtime

The `SingleThreadedAgentRuntime` processes messages using a single asyncio queue:

```python
# From: _single_threaded_agent_runtime.py
self._message_queue: Queue[...] = Queue()

async def _process_next(self) -> None:
    message_envelope = await self._message_queue.get()
    # Process in a background task
    task = asyncio.create_task(self._process_send(message_envelope))
```

**Key characteristics:**
- Messages are processed concurrently (each in its own task)
- Queue ordering is preserved
- No parallelism across CPU cores

**When it's sufficient:**
- Development and testing
- Low-throughput applications
- Single-user applications

### Distributed gRPC Runtime

For scale, use the gRPC distributed runtime:

```python
from autogen_ext.runtimes.grpc import GrpcWorkerAgentRuntime

runtime = GrpcWorkerAgentRuntime(host_address="localhost:50051")
await runtime.start()
```

This enables:
- Multiple worker processes
- Cross-machine distribution
- Language interoperability (Python + .NET)

---

## Optimizing LLM Costs

LLM calls are typically your biggest cost. Here's how to optimize.

### Context Management

Smaller context = lower cost:

```python
from autogen_core.model_context import (
    BufferedChatCompletionContext,
    TokenLimitedChatCompletionContext
)

# Fixed buffer - simple but might lose context
agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_context=BufferedChatCompletionContext(buffer_size=10)
)

# Token budget - more precise
agent = AssistantAgent(
    name="assistant",
    model_client=model_client,
    model_context=TokenLimitedChatCompletionContext(
        token_limit=4000  # Stay under limit
    )
)
```

### Response Caching

Cache repeated queries:

```python
from autogen_ext.models.cache import CachedChatCompletionClient
from autogen_ext.cache_store import DiskCacheStore

cache = DiskCacheStore("./cache")
cached_client = CachedChatCompletionClient(
    client=OpenAIChatCompletionClient(model="gpt-4o"),
    cache=cache
)

agent = AssistantAgent(
    name="assistant",
    model_client=cached_client
)
```

### Model Selection

Use appropriate models for each task:

```python
# Expensive model for complex reasoning
complex_agent = AssistantAgent(
    name="analyst",
    model_client=OpenAIChatCompletionClient(model="gpt-4o")
)

# Cheaper model for simple routing
selector_client = OpenAIChatCompletionClient(model="gpt-4o-mini")
team = SelectorGroupChat(
    participants=[...],
    model_client=selector_client
)
```

### Tool Reflection

Disable reflection when tool results are self-explanatory:

```python
agent = AssistantAgent(
    name="calculator",
    model_client=model_client,
    tools=[calculate_tool],
    reflect_on_tool_use=False  # Return tool result directly
)
```

---

## Observability with OpenTelemetry

AutoGen integrates OpenTelemetry for tracing and monitoring.

### Enabling Tracing

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Configure provider
provider = TracerProvider()
processor = BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4317"))
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

# Runtime uses it automatically
runtime = SingleThreadedAgentRuntime(tracer_provider=provider)
```

### What's Traced

AutoGen creates spans for:
- `create` - Message creation
- `send` - Direct message dispatch
- `publish` - Pub/sub message dispatch
- `process` - Message handling by agent
- `intercept` - Intervention handlers

Span attributes include:
- `sender_agent_type`, `sender_agent_class`
- `recipient_agent_type`, `recipient_agent_class`
- `message_context` (serialized)
- `message` (serialized content)

### Structured Logging

```python
import logging

# Event logger for agent operations
event_logger = logging.getLogger("autogen_core.events")
event_logger.setLevel(logging.INFO)

# Add structured handler
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter(
    '{"time": "%(asctime)s", "event": %(message)s}'
))
event_logger.addHandler(handler)
```

Events logged:
- `MessageEvent` - Send/receive/publish/respond
- `MessageDroppedEvent` - Dropped by intervention
- `MessageHandlerExceptionEvent` - Handler errors
- `AgentConstructionExceptionEvent` - Factory failures

### Metrics to Monitor

| Metric | Source | Why It Matters |
|--------|--------|----------------|
| Message latency | Spans | UX / SLA compliance |
| LLM token usage | Model client | Cost control |
| Tool execution time | Tool spans | Bottleneck identification |
| Error rate | Exception events | Reliability |
| Queue depth | Runtime | Backpressure detection |

---

## Deployment Patterns

### Pattern 1: Simple CLI Application

```python
# app.py
import asyncio
from autogen_agentchat.agents import AssistantAgent

async def main():
    agent = AssistantAgent(...)
    result = await agent.run(task=input("Task: "))
    print(result.messages[-1].content)

if __name__ == "__main__":
    asyncio.run(main())
```

### Pattern 2: REST API Service

```python
# FastAPI server
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

# Create agent once
agent = AssistantAgent(
    name="assistant",
    model_client=OpenAIChatCompletionClient(model="gpt-4o")
)

class TaskRequest(BaseModel):
    task: str

@app.post("/run")
async def run_task(request: TaskRequest):
    result = await agent.run(task=request.task)
    return {"response": result.messages[-1].content}
```

### Pattern 3: Streaming WebSocket

```python
from fastapi import FastAPI, WebSocket

app = FastAPI()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    task = await websocket.receive_text()

    agent = AssistantAgent(
        name="assistant",
        model_client=model_client,
        model_client_stream=True
    )

    async for event in agent.run_stream(task=task):
        if isinstance(event, ModelClientStreamingChunkEvent):
            await websocket.send_text(event.content)

    await websocket.close()
```

### Pattern 4: Background Workers

```python
# Celery task
from celery import Celery
import asyncio

app = Celery('tasks', broker='redis://localhost:6379')

@app.task
def run_agent_task(task: str):
    async def _run():
        agent = AssistantAgent(...)
        result = await agent.run(task=task)
        return result.messages[-1].content

    return asyncio.run(_run())
```

---

## Scaling Strategies

### Horizontal Scaling

Deploy multiple API instances behind a load balancer:

```yaml
# docker-compose.yml
services:
  agent-api:
    image: my-agent-api
    deploy:
      replicas: 4
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}

  nginx:
    image: nginx
    ports:
      - "80:80"
    depends_on:
      - agent-api
```

**Considerations:**
- Agents are stateless per request
- State persistence needed for multi-turn conversations
- Use Redis/database for shared state

### State Persistence

Store agent state between requests:

```python
import redis
import json

redis_client = redis.Redis()

async def get_or_create_agent(session_id: str):
    agent = AssistantAgent(
        name="assistant",
        model_client=model_client
    )

    # Load previous state
    state_json = redis_client.get(f"agent:{session_id}")
    if state_json:
        state = json.loads(state_json)
        await agent.load_state(state)

    return agent

async def save_agent_state(session_id: str, agent):
    state = await agent.save_state()
    redis_client.set(
        f"agent:{session_id}",
        json.dumps(state),
        ex=3600  # 1 hour TTL
    )
```

### Rate Limiting

Protect your LLM budget:

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@app.post("/run")
@limiter.limit("10/minute")
async def run_task(request: TaskRequest):
    ...
```

### Connection Pooling

For external integrations:

```python
import httpx

# Create client once, reuse
http_client = httpx.AsyncClient(
    limits=httpx.Limits(max_keepalive_connections=10)
)

async def fetch_tool(url: str) -> str:
    response = await http_client.get(url)
    return response.text
```

---

## Error Handling in Production

### Retry Logic

```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10)
)
async def resilient_agent_call(agent, task):
    return await agent.run(task=task)
```

### Graceful Degradation

```python
async def run_with_fallback(task: str):
    try:
        # Try primary model
        agent = AssistantAgent(
            name="assistant",
            model_client=OpenAIChatCompletionClient(model="gpt-4o")
        )
        return await agent.run(task=task)
    except Exception as e:
        logger.warning(f"Primary failed: {e}, using fallback")
        # Fall back to cheaper model
        agent = AssistantAgent(
            name="assistant",
            model_client=OpenAIChatCompletionClient(model="gpt-3.5-turbo")
        )
        return await agent.run(task=task)
```

### Circuit Breaker

```python
from circuitbreaker import circuit

@circuit(failure_threshold=5, recovery_timeout=30)
async def call_external_service(data):
    # If this fails 5 times, circuit opens for 30s
    return await external_api.call(data)
```

---

## Docker Deployment

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install playwright browsers (if using web-surfer)
RUN playwright install chromium

# Copy application
COPY . .

# Run with gunicorn
CMD ["gunicorn", "app:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "4", "-b", "0.0.0.0:8000"]
```

### Environment Configuration

```python
# config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    openai_api_key: str
    model_name: str = "gpt-4o"
    redis_url: str = "redis://localhost:6379"
    log_level: str = "INFO"

    class Config:
        env_file = ".env"

settings = Settings()
```

---

## Monitoring Dashboard

Key metrics to display:

```python
# Prometheus metrics example
from prometheus_client import Counter, Histogram

AGENT_REQUESTS = Counter(
    'agent_requests_total',
    'Total agent requests',
    ['agent_name', 'status']
)

REQUEST_LATENCY = Histogram(
    'agent_request_latency_seconds',
    'Agent request latency',
    ['agent_name']
)

async def monitored_run(agent, task):
    with REQUEST_LATENCY.labels(agent.name).time():
        try:
            result = await agent.run(task=task)
            AGENT_REQUESTS.labels(agent.name, 'success').inc()
            return result
        except Exception as e:
            AGENT_REQUESTS.labels(agent.name, 'error').inc()
            raise
```

---

## Production Checklist

### Before Launch

- [ ] Configure appropriate model context limits
- [ ] Enable response caching for repeated queries
- [ ] Set up OpenTelemetry tracing
- [ ] Configure structured logging
- [ ] Implement rate limiting
- [ ] Add health check endpoints
- [ ] Set up alerting on error rates
- [ ] Document recovery procedures

### Monitoring

- [ ] Track LLM token usage
- [ ] Monitor message queue depth
- [ ] Alert on error rate spikes
- [ ] Track latency percentiles
- [ ] Monitor external API health

### Security

- [ ] Secure API keys (use secrets manager)
- [ ] Validate all inputs
- [ ] Implement authentication/authorization
- [ ] Use sandboxed code execution (Docker)
- [ ] Audit intervention handlers

---

## Key Takeaways

1. **Single-threaded runtime** is fine for development; use gRPC for scale
2. **Optimize LLM costs** with context limits, caching, and model selection
3. **OpenTelemetry** provides comprehensive observability out of the box
4. **State persistence** enables multi-turn conversations at scale
5. **Error handling** must include retries, fallbacks, and circuit breakers
6. **Monitor everything** - tokens, latency, errors, queue depth

---

## Series Conclusion

We've covered AutoGen from architecture to production deployment:

1. **Architecture** - Layered design, Actor model, message passing
2. **AssistantAgent** - The workhorse component
3. **Patterns** - Protocols, configuration, testing
4. **Orchestration** - Teams, handoffs, termination
5. **Extension** - Custom agents, tools, integrations
6. **Production** - Performance, observability, deployment

AutoGen provides a solid foundation for building multi-agent AI systems. Its layered architecture lets you start simple and grow complex as needed. The investment in learning its patterns pays off in maintainable, scalable agent applications.

Happy building!

---

## References

- Source: [`_single_threaded_agent_runtime.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py)
- Source: [`_telemetry/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_telemetry)
- [OpenTelemetry Python](https://opentelemetry.io/docs/instrumentation/python/)
- [AutoGen Studio Dockerfile](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-studio/Dockerfile)
