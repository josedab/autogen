# RFC-0007: Distributed Runtime Improvements

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Enhance the distributed gRPC runtime with improved scalability, fault tolerance, and operational features. This enables production deployment at scale with proper monitoring and recovery.

## Motivation

### Current State

AutoGen has a gRPC-based distributed runtime:

```python
# Current capabilities
- Worker runtime connects to host
- Message serialization with protobuf
- Cross-language support (Python + .NET)
```

### Gaps

1. **No auto-scaling**: Fixed worker count
2. **No fault tolerance**: Worker failure kills session
3. **No load balancing**: Random assignment
4. **Limited monitoring**: Basic logging only
5. **No state recovery**: Lost on crash

## Detailed Design

### Enhanced Worker Runtime

```python
class EnhancedWorkerRuntime(GrpcWorkerAgentRuntime):
    def __init__(
        self,
        host_address: str,
        *,
        worker_id: str | None = None,
        max_concurrent: int = 100,
        heartbeat_interval: float = 5.0,
        reconnect_attempts: int = 3,
        state_backend: StateBackend | None = None
    ):
        self._heartbeat_interval = heartbeat_interval
        self._state_backend = state_backend
        self._reconnect_attempts = reconnect_attempts

    async def start(self):
        await super().start()
        # Start heartbeat
        asyncio.create_task(self._heartbeat_loop())
        # Recover state if available
        if self._state_backend:
            await self._recover_state()

    async def _heartbeat_loop(self):
        while self._running:
            try:
                await self._send_heartbeat()
                await asyncio.sleep(self._heartbeat_interval)
            except Exception as e:
                logger.error(f"Heartbeat failed: {e}")
                await self._attempt_reconnect()

    async def _recover_state(self):
        """Recover agent state from backend."""
        state = await self._state_backend.load(self._worker_id)
        for agent_id, agent_state in state.items():
            agent = await self._get_agent(agent_id)
            await agent.load_state(agent_state)
```

### Host with Load Balancing

```python
class EnhancedRuntimeHost:
    def __init__(
        self,
        address: str,
        *,
        load_balancer: LoadBalancer | None = None,
        health_checker: HealthChecker | None = None
    ):
        self._load_balancer = load_balancer or RoundRobinBalancer()
        self._health_checker = health_checker or GrpcHealthChecker()
        self._workers: dict[str, WorkerInfo] = {}

    async def route_message(self, message, recipient):
        # Find healthy workers for this agent type
        workers = self._get_workers_for_type(recipient.type)
        healthy = [w for w in workers if w.is_healthy]

        if not healthy:
            raise NoHealthyWorkersError(recipient.type)

        # Select worker
        worker = self._load_balancer.select(healthy, message)

        # Send message
        return await worker.send(message, recipient)
```

### State Backend

```python
class StateBackend(Protocol):
    """Backend for persisting agent state."""

    async def save(self, worker_id: str, state: dict) -> None: ...
    async def load(self, worker_id: str) -> dict: ...
    async def delete(self, worker_id: str) -> None: ...

class RedisStateBackend(StateBackend):
    def __init__(self, redis_url: str):
        self._redis = aioredis.from_url(redis_url)

    async def save(self, worker_id: str, state: dict):
        await self._redis.set(
            f"autogen:state:{worker_id}",
            json.dumps(state),
            ex=3600  # 1 hour TTL
        )

    async def load(self, worker_id: str) -> dict:
        data = await self._redis.get(f"autogen:state:{worker_id}")
        return json.loads(data) if data else {}
```

### Load Balancers

```python
class LoadBalancer(Protocol):
    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo: ...

class RoundRobinBalancer(LoadBalancer):
    def __init__(self):
        self._counter = 0

    def select(self, workers, message):
        self._counter += 1
        return workers[self._counter % len(workers)]

class LeastConnectionsBalancer(LoadBalancer):
    def select(self, workers, message):
        return min(workers, key=lambda w: w.active_connections)

class ConsistentHashBalancer(LoadBalancer):
    def select(self, workers, message):
        # Route same agent to same worker
        hash_key = hash(message.recipient)
        return workers[hash_key % len(workers)]
```

### Health Checking

```python
class HealthChecker:
    async def check(self, worker: WorkerInfo) -> bool:
        try:
            response = await worker.stub.Health(
                HealthRequest(),
                timeout=5.0
            )
            return response.status == "SERVING"
        except Exception:
            return False

# Usage in host
async def _health_check_loop(self):
    while self._running:
        for worker in self._workers.values():
            worker.is_healthy = await self._health_checker.check(worker)
        await asyncio.sleep(10)
```

### Kubernetes Deployment

```yaml
# kubernetes/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: autogen-worker
spec:
  replicas: 3
  selector:
    matchLabels:
      app: autogen-worker
  template:
    spec:
      containers:
        - name: worker
          image: autogen-worker:latest
          resources:
            requests:
              memory: "512Mi"
              cpu: "500m"
          livenessProbe:
            grpc:
              port: 50051
          readinessProbe:
            grpc:
              port: 50051
          env:
            - name: HOST_ADDRESS
              value: "autogen-host:50050"
            - name: REDIS_URL
              value: "redis://redis:6379"

---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: autogen-worker-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: autogen-worker
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

## Implementation Plan

### Phase 1: Core Improvements (10 days)
1. Enhanced worker with heartbeat
2. State backend interface
3. Redis state backend

### Phase 2: Load Balancing (8 days)
1. Load balancer interface
2. Multiple strategies
3. Health checking

### Phase 3: Kubernetes (7 days)
1. Kubernetes manifests
2. Auto-scaling configuration
3. Helm chart

### Phase 4: Documentation (5 days)
1. Deployment guide
2. Operations runbook
3. Troubleshooting guide

**Total Effort:** 30 dev-days

## Backwards Compatibility

- **Extends existing**: Current gRPC runtime continues to work
- **Optional features**: New features opt-in
- **Protocol compatible**: No protobuf changes

## Alternatives Considered

### 1. Different RPC Framework

Use HTTP/2 or message queues.

**Rejected because:**
- gRPC already implemented
- Good performance
- Cross-language support

### 2. Actor Framework

Use Ray or Akka.

**Considered for future:** Could wrap existing runtime.

## Success Criteria

- [ ] 10x throughput vs single-threaded
- [ ] Worker recovery in < 30s
- [ ] Zero message loss during failover
- [ ] Auto-scaling working on K8s
- [ ] < 1% message routing overhead

## References

- Current gRPC runtime: [`runtimes/grpc/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-ext/src/autogen_ext/runtimes/grpc)
- [gRPC Health Checking](https://grpc.io/docs/guides/health-checking/)
