# RFC-0014: Agent Observability Dashboard

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Create a real-time web dashboard for visualizing agent interactions, message flows, tool executions, and system health. This goes beyond logs to provide interactive visualization and debugging.

## Motivation

### Current State

Observability is limited to:
- OpenTelemetry traces (require external tools)
- Structured logs (text-based)
- No real-time visualization
- No interactive debugging

### Problems

1. **Debugging is hard**: Tracing message flows requires log analysis
2. **No real-time view**: Can't see what agents are doing right now
3. **Team patterns unclear**: Hard to visualize multi-agent interactions
4. **Tool execution opaque**: Don't know what tools are being called
5. **Performance unknown**: No visibility into bottlenecks
6. **No alerts**: Can't monitor for issues proactively

### User Pain

"I spent 3 hours trying to understand why my agent team wasn't working. A visualization would have shown the issue in 30 seconds."

## Detailed Design

### Dashboard Architecture

```
┌─────────────────────────────────────────┐
│         Frontend (React)                │
│  - Live Agent Graph                     │
│  - Message Flow Timeline                │
│  - Performance Metrics                  │
│  - Tool Execution Log                   │
└─────────────────────────────────────────┘
                    ↕ WebSocket
┌─────────────────────────────────────────┐
│      Dashboard Server (FastAPI)         │
│  - WebSocket Hub                        │
│  - Event Aggregation                    │
│  - Query API                            │
└─────────────────────────────────────────┘
                    ↕
┌─────────────────────────────────────────┐
│      Event Collector                    │
│  - Runtime Events                       │
│  - Metrics                              │
│  - Traces                               │
└─────────────────────────────────────────┘
```

### Event Collector

```python
# autogen_observability/collector.py

class DashboardEventCollector(InterventionHandler):
    """Collect events for dashboard."""

    def __init__(self, dashboard_server: DashboardServer):
        self._server = dashboard_server

    async def on_send(self, message, message_context, recipient):
        """Collect send event."""

        event = AgentMessageEvent(
            event_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            type="message_send",
            sender=str(message_context.sender) if message_context.sender else None,
            receiver=str(recipient),
            message_type=type(message).__name__,
            message_summary=self._summarize(message),
            is_rpc=message_context.is_rpc
        )

        await self._server.emit_event(event)

        return message

    async def on_publish(self, message, message_context):
        """Collect publish event."""

        event = AgentMessageEvent(
            event_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            type="message_publish",
            sender=str(message_context.sender) if message_context.sender else None,
            receiver=None,
            topic=str(message_context.topic_id),
            message_type=type(message).__name__,
            message_summary=self._summarize(message)
        )

        await self._server.emit_event(event)

        return message

class AgentMessageEvent(BaseModel):
    event_id: str
    timestamp: datetime
    type: str
    sender: str | None
    receiver: str | None
    topic: str | None = None
    message_type: str
    message_summary: str
    is_rpc: bool = False
```

### Dashboard Server

```python
# autogen_observability/server.py

class DashboardServer:
    """WebSocket server for dashboard."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self._app = FastAPI()
        self._host = host
        self._port = port

        # Active WebSocket connections
        self._connections: set[WebSocket] = set()

        # Event buffer for late joiners
        self._event_buffer: deque[BaseEvent] = deque(maxlen=1000)

        # Setup routes
        self._setup_routes()

    def _setup_routes(self):
        @self._app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            await websocket.accept()
            self._connections.add(websocket)

            try:
                # Send buffered events
                for event in self._event_buffer:
                    await websocket.send_json(event.model_dump())

                # Keep connection alive
                while True:
                    await websocket.receive_text()

            except WebSocketDisconnect:
                self._connections.remove(websocket)

        @self._app.get("/api/agents")
        async def get_agents():
            """Get all active agents."""
            return {"agents": self._get_active_agents()}

        @self._app.get("/api/events")
        async def get_events(
            limit: int = 100,
            event_type: str | None = None
        ):
            """Query historical events."""
            events = list(self._event_buffer)

            if event_type:
                events = [e for e in events if e.type == event_type]

            return {"events": events[-limit:]}

    async def emit_event(self, event: BaseEvent):
        """Emit event to all connected clients."""

        # Buffer for history
        self._event_buffer.append(event)

        # Broadcast to all connections
        for connection in self._connections:
            try:
                await connection.send_json(event.model_dump())
            except Exception:
                # Connection closed, will be removed
                pass

    async def start(self):
        """Start dashboard server."""
        config = uvicorn.Config(
            self._app,
            host=self._host,
            port=self._port,
            log_level="info"
        )
        server = uvicorn.Server(config)
        await server.serve()
```

### Frontend Components

```typescript
// frontend/src/components/AgentGraph.tsx

interface AgentNode {
  id: string;
  name: string;
  type: string;
  status: 'active' | 'idle' | 'error';
  metrics: {
    messages_sent: number;
    messages_received: number;
    avg_latency_ms: number;
  };
}

interface MessageEdge {
  from: string;
  to: string;
  message_type: string;
  timestamp: string;
}

export function AgentGraph() {
  const [nodes, setNodes] = useState<AgentNode[]>([]);
  const [edges, setEdges] = useState<MessageEdge[]>([]);

  useEffect(() => {
    const ws = new WebSocket('ws://localhost:8765/ws');

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);

      if (data.type === 'message_send') {
        // Add edge for message
        setEdges(prev => [...prev, {
          from: data.sender,
          to: data.receiver,
          message_type: data.message_type,
          timestamp: data.timestamp
        }]);

        // Update node status
        updateNodeStatus(data.sender, 'active');
        updateNodeStatus(data.receiver, 'active');
      }
    };

    return () => ws.close();
  }, []);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      fitView
    >
      <Controls />
      <Background />
    </ReactFlow>
  );
}
```

```typescript
// frontend/src/components/MessageTimeline.tsx

export function MessageTimeline() {
  const [events, setEvents] = useState<MessageEvent[]>([]);

  useEffect(() => {
    const ws = new WebSocket('ws://localhost:8765/ws');

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      setEvents(prev => [...prev, data].slice(-100)); // Keep last 100
    };

    return () => ws.close();
  }, []);

  return (
    <div className="timeline">
      {events.map(event => (
        <TimelineEvent
          key={event.event_id}
          timestamp={event.timestamp}
          sender={event.sender}
          receiver={event.receiver}
          messageType={event.message_type}
          summary={event.message_summary}
        />
      ))}
    </div>
  );
}
```

### Metrics Dashboard

```python
# autogen_observability/metrics.py

class MetricsCollector:
    """Collect runtime metrics for dashboard."""

    def __init__(self):
        self._metrics: dict[str, Metric] = {}

    def record_message(
        self,
        agent_id: str,
        direction: str,  # "sent" or "received"
        duration_ms: float | None = None
    ):
        """Record message metric."""

        key = f"agent.{agent_id}.messages.{direction}"
        if key not in self._metrics:
            self._metrics[key] = Counter()

        self._metrics[key].increment()

        if duration_ms:
            latency_key = f"agent.{agent_id}.latency"
            if latency_key not in self._metrics:
                self._metrics[latency_key] = Histogram()

            self._metrics[latency_key].record(duration_ms)

    def get_metrics(self) -> dict[str, Any]:
        """Get current metrics."""
        return {
            key: metric.value()
            for key, metric in self._metrics.items()
        }

class Counter:
    def __init__(self):
        self._value = 0

    def increment(self, amount: int = 1):
        self._value += amount

    def value(self) -> int:
        return self._value

class Histogram:
    def __init__(self):
        self._values: list[float] = []

    def record(self, value: float):
        self._values.append(value)

    def value(self) -> dict:
        if not self._values:
            return {"count": 0}

        return {
            "count": len(self._values),
            "mean": statistics.mean(self._values),
            "p50": statistics.median(self._values),
            "p95": self._percentile(self._values, 95),
            "p99": self._percentile(self._values, 99)
        }
```

## Example Usage

### Enable Dashboard

```python
from autogen_observability import DashboardServer, DashboardEventCollector

# Start dashboard server
dashboard = DashboardServer(host="0.0.0.0", port=8765)
asyncio.create_task(dashboard.start())

# Create runtime with collector
collector = DashboardEventCollector(dashboard)

runtime = SingleThreadedAgentRuntime(
    intervention_handlers=[collector]
)

# Agents now visible in dashboard at http://localhost:8765
```

### View Dashboard

```bash
# Start dashboard
autogen-dashboard --port 8765

# Open browser to http://localhost:8765

# See real-time:
# - Agent graph with live message flows
# - Message timeline
# - Performance metrics
# - Tool execution log
```

### Custom Metrics

```python
# Add custom metrics
metrics = MetricsCollector()

@metrics.track("custom_operation")
async def my_operation():
    # Operation tracked automatically
    pass

# View in dashboard
```

## Implementation Plan

### Phase 1: Event Collection (3 days)
1. Event collector
2. Event models
3. Runtime integration

### Phase 2: Backend Server (4 days)
1. FastAPI server
2. WebSocket hub
3. Query API

### Phase 3: Frontend (6 days)
1. React setup
2. Agent graph component
3. Timeline component
4. Metrics display

### Phase 4: Polish (2 days)
1. Styling
2. Documentation
3. Examples

**Total Effort:** 15 dev-days

## Backwards Compatibility

- **Purely additive**: Optional dashboard
- **No runtime changes**: Uses intervention handlers
- **Opt-in**: Start dashboard explicitly

## Alternatives Considered

### 1. Use Grafana/Prometheus

Build on existing observability tools.

**Kept as complementary:** Good for metrics, but need agent-specific visualization.

### 2. CLI-Based Dashboard

Terminal-based like htop.

**Considered for future:** Good addition, but web is more powerful.

## Success Criteria

- [ ] Real-time visualization of agent interactions
- [ ] < 100ms latency for event display
- [ ] Support 100+ agents simultaneously
- [ ] 50% reduction in debugging time
- [ ] Intuitive UX for non-experts

## References

- [React Flow](https://reactflow.dev/) - For agent graphs
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- Current telemetry: [`_telemetry/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_telemetry)
