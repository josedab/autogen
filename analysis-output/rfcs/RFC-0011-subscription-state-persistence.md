# RFC-0011: Subscription State Persistence

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Implement persistence for subscription state in agent runtimes. Currently subscriptions are lost when runtime restarts, breaking production deployments that need to survive restarts, crashes, or deployments.

## Motivation

### Current State

From the runtime code:

```python
# autogen_core/_single_threaded_agent_runtime.py:431-438
async def save_state(self) -> Mapping[str, Any]:
    """Save the state of all instantiated agents.

    .. note::
        This method does not currently save the subscription state.
        We will add this in the future.
    """
```

Subscriptions are only in memory and lost on restart.

### Problems

1. **No restart tolerance**: Runtime restart loses all subscriptions
2. **Manual reconfiguration**: Must re-register subscriptions after restart
3. **Downtime during deployments**: Can't do rolling deployments
4. **Race conditions**: Messages may be missed during restart
5. **Production blocker**: Can't deploy to production reliably

### Real-World Impact

A production deployment requires:
```python
# Must run after EVERY restart
await agent_a.register(runtime, ...)
await agent_b.register(runtime, ...)
await runtime.add_subscription(...)
await runtime.add_subscription(...)
# ... hundreds more
```

This is error-prone and prevents zero-downtime deployments.

## Detailed Design

### Subscription State Schema

```python
# autogen_core/persistence.py

class SubscriptionState(BaseModel):
    """Persistent subscription state."""

    subscription_id: str
    subscription_type: str  # "type", "type_prefix", "default"
    topic_type: str
    topic_source: str
    agent_type: str

    # For type subscriptions
    message_types: list[str] | None = None

    # For filtering
    filter_func: str | None = None  # Serialized filter

    created_at: datetime
    updated_at: datetime

class RuntimeState(BaseModel):
    """Complete runtime state."""

    subscriptions: list[SubscriptionState]
    agent_factories: dict[str, str]  # type -> factory path
    version: str = "1.0"
    saved_at: datetime
```

### Persistence Backend

```python
class PersistenceBackend(Protocol):
    """Backend for persisting runtime state."""

    async def save_subscriptions(
        self,
        subscriptions: list[SubscriptionState]
    ) -> None:
        """Save subscription state."""
        ...

    async def load_subscriptions(self) -> list[SubscriptionState]:
        """Load subscription state."""
        ...

    async def clear(self) -> None:
        """Clear all persisted state."""
        ...

class FilePersistenceBackend(PersistenceBackend):
    """File-based persistence."""

    def __init__(self, path: Path):
        self._path = path

    async def save_subscriptions(self, subscriptions: list[SubscriptionState]):
        state = RuntimeState(
            subscriptions=subscriptions,
            saved_at=datetime.utcnow()
        )

        self._path.write_text(state.model_dump_json(indent=2))

    async def load_subscriptions(self) -> list[SubscriptionState]:
        if not self._path.exists():
            return []

        data = self._path.read_text()
        state = RuntimeState.model_validate_json(data)
        return state.subscriptions

class RedisPersistenceBackend(PersistenceBackend):
    """Redis-based persistence."""

    def __init__(self, redis_url: str, key_prefix: str = "autogen:runtime"):
        self._redis = aioredis.from_url(redis_url)
        self._prefix = key_prefix

    async def save_subscriptions(self, subscriptions: list[SubscriptionState]):
        key = f"{self._prefix}:subscriptions"
        data = [s.model_dump() for s in subscriptions]
        await self._redis.set(key, json.dumps(data))

    async def load_subscriptions(self) -> list[SubscriptionState]:
        key = f"{self._prefix}:subscriptions"
        data = await self._redis.get(key)

        if not data:
            return []

        return [SubscriptionState(**s) for s in json.loads(data)]
```

### Enhanced Runtime

```python
class PersistentSingleThreadedAgentRuntime(SingleThreadedAgentRuntime):
    """Runtime with subscription persistence."""

    def __init__(
        self,
        *,
        persistence_backend: PersistenceBackend,
        auto_restore: bool = True,
        **kwargs
    ):
        super().__init__(**kwargs)
        self._persistence = persistence_backend
        self._auto_restore = auto_restore

    async def start(self):
        """Start runtime and restore subscriptions."""
        await super().start()

        if self._auto_restore:
            await self.restore_subscriptions()

    async def add_subscription(self, subscription: Subscription) -> None:
        """Add subscription and persist."""
        await super().add_subscription(subscription)

        # Persist immediately
        await self._persist_subscriptions()

    async def remove_subscription(self, id: str) -> None:
        """Remove subscription and persist."""
        await super().remove_subscription(id)

        # Persist immediately
        await self._persist_subscriptions()

    async def _persist_subscriptions(self):
        """Persist current subscriptions."""
        # Get all subscriptions
        subscriptions = await self._serialize_subscriptions()

        # Save
        await self._persistence.save_subscriptions(subscriptions)

    async def restore_subscriptions(self):
        """Restore subscriptions from persistence."""
        subscription_states = await self._persistence.load_subscriptions()

        for state in subscription_states:
            # Reconstruct subscription
            subscription = self._deserialize_subscription(state)

            # Add without re-persisting
            await super().add_subscription(subscription)

        logger.info(f"Restored {len(subscription_states)} subscriptions")

    async def _serialize_subscriptions(self) -> list[SubscriptionState]:
        """Serialize current subscriptions."""
        states = []

        # Access internal subscription manager
        for sub_id, subscription in self._subscription_manager._subscriptions.items():
            state = SubscriptionState(
                subscription_id=sub_id,
                subscription_type=self._get_subscription_type(subscription),
                topic_type=subscription.topic_id.type,
                topic_source=subscription.topic_id.source,
                agent_type=subscription.agent_type,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )

            if isinstance(subscription, TypeSubscription):
                state.message_types = [t.__name__ for t in subscription.message_types]

            states.append(state)

        return states

    def _deserialize_subscription(self, state: SubscriptionState) -> Subscription:
        """Reconstruct subscription from state."""
        if state.subscription_type == "type":
            return TypeSubscription(
                topic_type=state.topic_type,
                agent_type=state.agent_type,
                message_types=self._resolve_message_types(state.message_types)
            )
        elif state.subscription_type == "default":
            return DefaultSubscription(agent_type=state.agent_type)
        else:
            raise ValueError(f"Unknown subscription type: {state.subscription_type}")

    def _resolve_message_types(self, type_names: list[str]) -> list[type]:
        """Resolve message type names to types."""
        # This requires a type registry
        types = []
        for name in type_names:
            # Look up in registry
            msg_type = self._type_registry.get(name)
            if msg_type:
                types.append(msg_type)
            else:
                logger.warning(f"Could not resolve message type: {name}")
        return types
```

### Type Registry

```python
class MessageTypeRegistry:
    """Registry for message types."""

    def __init__(self):
        self._types: dict[str, type] = {}

    def register(self, message_type: type):
        """Register a message type."""
        self._types[message_type.__name__] = message_type

    def get(self, name: str) -> type | None:
        """Get message type by name."""
        return self._types.get(name)

    def register_from_module(self, module):
        """Auto-register all message types from module."""
        for name in dir(module):
            obj = getattr(module, name)
            if isinstance(obj, type) and hasattr(obj, "__annotations__"):
                self.register(obj)

# Global registry
message_type_registry = MessageTypeRegistry()

# Register common types
from autogen_agentchat.messages import TextMessage, HandoffMessage
message_type_registry.register(TextMessage)
message_type_registry.register(HandoffMessage)
```

## Example Usage

### Basic Persistence

```python
from autogen_core.persistence import FilePersistenceBackend
from autogen_core import PersistentSingleThreadedAgentRuntime

# Create runtime with persistence
runtime = PersistentSingleThreadedAgentRuntime(
    persistence_backend=FilePersistenceBackend(
        path=Path("/var/lib/autogen/subscriptions.json")
    ),
    auto_restore=True  # Restore on start
)

# Register agents and subscriptions as normal
await MyAgent.register(runtime, "my_agent", factory)
await runtime.add_subscription(TypeSubscription(
    topic_type="events",
    agent_type="my_agent"
))

# Start runtime - subscriptions automatically restored
runtime.start()

# ... runtime crash or restart ...

# On restart, subscriptions are automatically restored
runtime2 = PersistentSingleThreadedAgentRuntime(
    persistence_backend=FilePersistenceBackend(
        path=Path("/var/lib/autogen/subscriptions.json")
    )
)
runtime2.start()  # Subscriptions restored automatically!
```

### With Redis

```python
# Production setup with Redis
runtime = PersistentSingleThreadedAgentRuntime(
    persistence_backend=RedisPersistenceBackend(
        redis_url="redis://prod-redis:6379",
        key_prefix="prod:autogen"
    )
)

runtime.start()
```

### Manual Control

```python
# Disable auto-restore for testing
runtime = PersistentSingleThreadedAgentRuntime(
    persistence_backend=backend,
    auto_restore=False
)

runtime.start()

# Manually restore when ready
await runtime.restore_subscriptions()
```

## Implementation Plan

### Phase 1: Core Persistence (4 days)
1. Define state schemas
2. Persistence backend interface
3. File backend implementation

### Phase 2: Runtime Integration (4 days)
1. Enhanced runtime class
2. Serialization/deserialization
3. Auto-restore logic

### Phase 3: Type Registry (2 days)
1. Message type registry
2. Auto-registration
3. Resolution logic

### Phase 4: Additional Backends (2 days)
1. Redis backend
2. PostgreSQL backend
3. Documentation

**Total Effort:** 12 dev-days

## Backwards Compatibility

- **Opt-in feature**: Use new `PersistentSingleThreadedAgentRuntime`
- **Existing runtime unchanged**: `SingleThreadedAgentRuntime` still works
- **Migration path**: Easy to switch

## Alternatives Considered

### 1. Configuration-Based

Define subscriptions in YAML, reload on start.

**Rejected because:**
- Less flexible than code
- Can't handle dynamic subscriptions
- Doesn't scale

### 2. Event Sourcing

Store all subscription events and replay.

**Rejected because:**
- Over-engineering for this use case
- Complexity not justified

## Open Questions

1. **How to handle filter functions?**
   - Can't easily serialize lambdas
   - Require named functions?

2. **What about agent factory functions?**
   - Also can't serialize lambdas
   - Require importable paths

3. **Performance impact?**
   - Persist on every add/remove
   - Or batch periodically?

## Success Criteria

- [ ] Subscriptions survive runtime restart
- [ ] < 10ms persistence overhead per subscription
- [ ] 100% fidelity in restore
- [ ] Support for 10,000+ subscriptions
- [ ] Zero-downtime rolling deployments possible

## References

- Current limitation: [`_single_threaded_agent_runtime.py:431-438`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py#L431-L438)
- Subscription manager: [`_runtime_impl_helpers.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-core/src/autogen_core/_runtime_impl_helpers.py)
