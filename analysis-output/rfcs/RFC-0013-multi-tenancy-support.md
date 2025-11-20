# RFC-0013: Multi-Tenancy Support

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Implement multi-tenancy support for SaaS deployments, enabling multiple customers (tenants) to share infrastructure while maintaining complete isolation of data, agents, and resources.

## Motivation

### Current State

AutoGen has no built-in multi-tenancy:

```python
# All users share the same runtime
runtime = SingleThreadedAgentRuntime()

# No tenant isolation
agent_user_a = AssistantAgent(name="assistant", model_client=client)
agent_user_b = AssistantAgent(name="assistant", model_client=client)
# Both use same resources, can potentially interfere
```

### Problems

1. **No tenant isolation**: Agents from different customers can interact
2. **Data leakage risk**: Shared memory/state could expose data
3. **Resource contention**: One tenant can exhaust resources
4. **No quota management**: Can't limit per-tenant usage
5. **Billing complexity**: Can't attribute costs to tenants
6. **Security risk**: Cross-tenant attacks possible

### Business Impact

Building a SaaS product on AutoGen requires custom multi-tenancy, which is complex and error-prone. This RFC makes AutoGen SaaS-ready out of the box.

## Detailed Design

### Tenant Context

```python
# autogen_core/multi_tenancy/context.py

class TenantContext:
    """Tenant context information."""

    def __init__(
        self,
        tenant_id: str,
        name: str,
        tier: str = "free",
        quotas: TenantQuotas | None = None,
        metadata: dict | None = None
    ):
        self.tenant_id = tenant_id
        self.name = name
        self.tier = tier
        self.quotas = quotas or TenantQuotas()
        self.metadata = metadata or {}

class TenantQuotas(BaseModel):
    """Resource quotas for a tenant."""

    max_agents: int = 10
    max_concurrent_requests: int = 5
    max_tokens_per_day: int = 100_000
    max_storage_mb: int = 100
    max_sessions: int = 100

# Thread-local tenant context
_tenant_context: ContextVar[TenantContext | None] = ContextVar('tenant_context', default=None)

def get_current_tenant() -> TenantContext:
    """Get current tenant context."""
    tenant = _tenant_context.get()
    if tenant is None:
        raise RuntimeError("No tenant context set")
    return tenant

def set_tenant_context(tenant: TenantContext):
    """Set tenant context for current execution."""
    _tenant_context.set(tenant)

@contextmanager
def tenant_scope(tenant: TenantContext):
    """Execute code in tenant context."""
    token = _tenant_context.set(tenant)
    try:
        yield tenant
    finally:
        _tenant_context.reset(token)
```

### Multi-Tenant Runtime

```python
# autogen_core/multi_tenancy/runtime.py

class MultiTenantRuntime:
    """Runtime managing multiple tenant runtimes."""

    def __init__(
        self,
        *,
        tenant_store: TenantStore,
        quota_enforcer: QuotaEnforcer | None = None,
        isolation_level: str = "runtime"  # "runtime" or "process"
    ):
        self._tenant_store = tenant_store
        self._quota_enforcer = quota_enforcer or QuotaEnforcer()
        self._isolation_level = isolation_level

        # One runtime per tenant
        self._tenant_runtimes: dict[str, SingleThreadedAgentRuntime] = {}

    async def get_runtime(self, tenant_id: str) -> SingleThreadedAgentRuntime:
        """Get or create runtime for tenant."""

        # Check if runtime exists
        if tenant_id in self._tenant_runtimes:
            return self._tenant_runtimes[tenant_id]

        # Load tenant config
        tenant = await self._tenant_store.get_tenant(tenant_id)
        if not tenant:
            raise TenantNotFoundError(tenant_id)

        # Check quotas
        await self._quota_enforcer.check_can_create_runtime(tenant)

        # Create isolated runtime
        runtime = await self._create_tenant_runtime(tenant)
        self._tenant_runtimes[tenant_id] = runtime

        return runtime

    async def _create_tenant_runtime(
        self,
        tenant: TenantContext
    ) -> SingleThreadedAgentRuntime:
        """Create isolated runtime for tenant."""

        # Tenant-specific configuration
        runtime = SingleThreadedAgentRuntime(
            # Tenant-specific tracer
            tracer_provider=self._create_tenant_tracer(tenant),

            # Tenant-specific intervention handlers
            intervention_handlers=[
                TenantIsolationHandler(tenant.tenant_id),
                QuotaEnforcementHandler(tenant.quotas)
            ]
        )

        # Set up tenant-specific subscriptions
        await self._setup_tenant_subscriptions(runtime, tenant)

        return runtime

    async def execute_for_tenant(
        self,
        tenant_id: str,
        agent_id: str,
        message: Any
    ) -> Any:
        """Execute agent call in tenant context."""

        tenant = await self._tenant_store.get_tenant(tenant_id)

        with tenant_scope(tenant):
            # Check quotas before execution
            await self._quota_enforcer.check_request(tenant)

            # Get tenant runtime
            runtime = await self.get_runtime(tenant_id)

            # Execute
            return await runtime.send_message(
                message,
                recipient=AgentId(agent_id, "default")
            )
```

### Tenant Isolation Handler

```python
class TenantIsolationHandler(InterventionHandler):
    """Ensure messages stay within tenant boundary."""

    def __init__(self, tenant_id: str):
        self._tenant_id = tenant_id

    async def on_send(self, message, message_context, recipient):
        """Verify message stays within tenant."""

        # Check recipient belongs to same tenant
        recipient_tenant = self._get_tenant_for_agent(recipient)

        if recipient_tenant != self._tenant_id:
            raise TenantIsolationViolation(
                f"Agent {recipient} does not belong to tenant {self._tenant_id}"
            )

        return message

    async def on_publish(self, message, message_context):
        """Ensure publish stays within tenant."""

        # Add tenant ID to message metadata
        if not hasattr(message, "_tenant_id"):
            message._tenant_id = self._tenant_id

        return message
```

### Quota Enforcement

```python
class QuotaEnforcer:
    """Enforce tenant quotas."""

    def __init__(self, usage_tracker: UsageTracker):
        self._tracker = usage_tracker

    async def check_request(self, tenant: TenantContext):
        """Check if tenant can make another request."""

        # Get current usage
        usage = await self._tracker.get_usage(tenant.tenant_id)

        # Check concurrent requests
        if usage.concurrent_requests >= tenant.quotas.max_concurrent_requests:
            raise QuotaExceededError(
                f"Concurrent request limit exceeded: {usage.concurrent_requests}"
            )

        # Check daily tokens
        if usage.tokens_today >= tenant.quotas.max_tokens_per_day:
            raise QuotaExceededError("Daily token quota exceeded")

        # Check active agents
        if usage.active_agents >= tenant.quotas.max_agents:
            raise QuotaExceededError("Maximum agents limit reached")

    async def record_usage(
        self,
        tenant_id: str,
        *,
        tokens: int = 0,
        storage_mb: float = 0
    ):
        """Record resource usage."""

        await self._tracker.increment(
            tenant_id,
            tokens=tokens,
            storage_mb=storage_mb
        )

class UsageTracker:
    """Track tenant resource usage."""

    def __init__(self, storage: UsageStorage):
        self._storage = storage

    async def get_usage(self, tenant_id: str) -> TenantUsage:
        """Get current usage for tenant."""
        return await self._storage.get_usage(tenant_id)

    async def increment(
        self,
        tenant_id: str,
        **increments
    ):
        """Increment usage counters."""
        await self._storage.increment(tenant_id, increments)

class TenantUsage(BaseModel):
    tenant_id: str
    concurrent_requests: int = 0
    active_agents: int = 0
    tokens_today: int = 0
    storage_mb: float = 0
    last_updated: datetime
```

### Tenant Store

```python
class TenantStore(Protocol):
    """Store for tenant configurations."""

    async def get_tenant(self, tenant_id: str) -> TenantContext | None: ...

    async def create_tenant(self, tenant: TenantContext) -> None: ...

    async def update_tenant(self, tenant: TenantContext) -> None: ...

    async def delete_tenant(self, tenant_id: str) -> None: ...

    async def list_tenants(self) -> list[TenantContext]: ...

class DatabaseTenantStore(TenantStore):
    """Database-backed tenant store."""

    def __init__(self, db_url: str):
        self._engine = create_async_engine(db_url)

    async def get_tenant(self, tenant_id: str) -> TenantContext | None:
        async with AsyncSession(self._engine) as session:
            result = await session.execute(
                select(TenantModel).where(TenantModel.id == tenant_id)
            )
            tenant_model = result.scalar_one_or_none()

            if not tenant_model:
                return None

            return TenantContext(
                tenant_id=tenant_model.id,
                name=tenant_model.name,
                tier=tenant_model.tier,
                quotas=TenantQuotas(**tenant_model.quotas),
                metadata=tenant_model.metadata
            )
```

### Data Isolation

```python
class TenantAwareMemory(Memory):
    """Memory with tenant isolation."""

    def __init__(self, base_memory: Memory):
        self._base = base_memory

    async def add(self, content: str, **kwargs) -> str:
        """Add memory with tenant tagging."""

        tenant = get_current_tenant()

        # Add tenant ID to metadata
        metadata = kwargs.get("metadata", {})
        metadata["tenant_id"] = tenant.tenant_id

        return await self._base.add(content, metadata=metadata, **kwargs)

    async def query(self, query: str, **kwargs) -> list[MemoryItem]:
        """Query only tenant's memories."""

        tenant = get_current_tenant()

        # Filter by tenant
        results = await self._base.query(query, **kwargs)

        return [
            item for item in results
            if item.metadata.get("tenant_id") == tenant.tenant_id
        ]
```

## Example Usage

### Basic Multi-Tenancy

```python
from autogen_core.multi_tenancy import MultiTenantRuntime, TenantContext

# Create multi-tenant runtime
mt_runtime = MultiTenantRuntime(
    tenant_store=DatabaseTenantStore(db_url="postgresql://..."),
    quota_enforcer=QuotaEnforcer(usage_tracker)
)

# Create tenants
tenant_a = TenantContext(
    tenant_id="company-a",
    name="Company A",
    tier="enterprise",
    quotas=TenantQuotas(
        max_agents=100,
        max_concurrent_requests=50,
        max_tokens_per_day=1_000_000
    )
)

tenant_b = TenantContext(
    tenant_id="company-b",
    name="Company B",
    tier="free",
    quotas=TenantQuotas(
        max_agents=5,
        max_concurrent_requests=2,
        max_tokens_per_day=10_000
    )
)

# Execute for tenant A
result_a = await mt_runtime.execute_for_tenant(
    tenant_id="company-a",
    agent_id="assistant",
    message=Request(content="Process data")
)

# Execute for tenant B (completely isolated)
result_b = await mt_runtime.execute_for_tenant(
    tenant_id="company-b",
    agent_id="assistant",
    message=Request(content="Different data")
)
```

### Web API with Multi-Tenancy

```python
from fastapi import FastAPI, Depends, Header

app = FastAPI()

async def get_tenant_id(x_tenant_id: str = Header()) -> str:
    """Extract tenant ID from header."""
    return x_tenant_id

@app.post("/run")
async def run_agent(
    request: TaskRequest,
    tenant_id: str = Depends(get_tenant_id)
):
    """Run agent for tenant."""

    try:
        result = await mt_runtime.execute_for_tenant(
            tenant_id=tenant_id,
            agent_id="assistant",
            message=request.task
        )

        return {"result": result}

    except QuotaExceededError as e:
        raise HTTPException(status_code=429, detail=str(e))
    except TenantNotFoundError:
        raise HTTPException(status_code=404, detail="Tenant not found")
```

## Implementation Plan

### Phase 1: Core Multi-Tenancy (5 days)
1. Tenant context
2. Multi-tenant runtime
3. Tenant store

### Phase 2: Isolation (4 days)
1. Isolation handlers
2. Data isolation
3. Testing

### Phase 3: Quotas (3 days)
1. Quota enforcer
2. Usage tracker
3. Limits

### Phase 4: Integration (3 days)
1. API integration
2. Documentation
3. Migration guide

**Total Effort:** 15 dev-days

## Backwards Compatibility

- **Opt-in feature**: Use `MultiTenantRuntime` explicitly
- **Single-tenant mode**: Use existing runtime as before
- **No breaking changes**: All additions

## Alternatives Considered

### 1. Process-Level Isolation

Run separate processes per tenant.

**Kept as option:** `isolation_level="process"` parameter.

### 2. Kubernetes Namespaces

Use K8s for isolation.

**Complementary:** Good for deployment, but need app-level too.

## Open Questions

1. **How to handle tenant migrations?**
   - Move data between tenants
   - Merge/split tenants

2. **Cross-tenant features?**
   - Admin agents seeing all tenants
   - Controlled cross-tenant communication

3. **Hibernation?**
   - Pause unused tenant runtimes
   - Save resources

## Success Criteria

- [ ] Complete data isolation between tenants
- [ ] Quota enforcement with < 5ms overhead
- [ ] Support 1,000+ tenants on single instance
- [ ] Zero cross-tenant data leaks in security audit
- [ ] Easy migration from single to multi-tenant

## References

- [Multi-Tenancy Patterns](https://docs.microsoft.com/en-us/azure/architecture/guide/multitenant/overview)
- [SaaS Tenant Isolation](https://aws.amazon.com/blogs/apn/isolating-saas-tenants-with-dynamically-generated-iam-policies/)
