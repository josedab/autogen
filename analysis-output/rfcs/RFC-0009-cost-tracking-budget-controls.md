# RFC-0009: Cost Tracking and Budget Controls

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Implement comprehensive cost tracking for LLM API calls with budget controls, alerts, and cost attribution by agent, session, and user. This prevents unexpected bills and enables cost optimization in production.

## Motivation

### Current State

AutoGen makes LLM calls but doesn't track costs:

```python
# No cost visibility
agent = AssistantAgent(name="assistant", model_client=client)
result = await agent.run(task)  # How much did this cost?
```

### Problems

1. **No cost visibility**: Don't know what each interaction costs
2. **Budget overruns**: No way to prevent expensive runaway agents
3. **No attribution**: Can't attribute costs to users/sessions
4. **No optimization data**: Don't know where to optimize
5. **Billing surprise**: Discover costs only on monthly bill

### Real-World Impact

A customer reported a $5,000 unexpected bill from a test agent that ran overnight with a bug causing infinite tool calls. This RFC would have prevented it.

## Detailed Design

### Cost Tracking Interface

```python
# autogen_core/cost_tracking.py

class CostTracker(Protocol):
    """Track LLM and tool execution costs."""

    async def record_model_call(
        self,
        *,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        session_id: str | None = None,
        agent_id: str | None = None,
        user_id: str | None = None
    ) -> Cost:
        """Record a model call and calculate cost."""
        ...

    async def record_tool_call(
        self,
        *,
        tool_name: str,
        duration_ms: float,
        session_id: str | None = None,
        agent_id: str | None = None
    ) -> Cost:
        """Record a tool execution."""
        ...

    async def get_cost(
        self,
        *,
        session_id: str | None = None,
        agent_id: str | None = None,
        user_id: str | None = None,
        time_range: tuple[datetime, datetime] | None = None
    ) -> CostReport:
        """Get cost report."""
        ...

class Cost(BaseModel):
    amount_usd: Decimal
    currency: str = "USD"
    breakdown: dict[str, Decimal]  # e.g., {"prompt": 0.001, "completion": 0.002}

class CostReport(BaseModel):
    total_cost: Decimal
    by_model: dict[str, Decimal]
    by_agent: dict[str, Decimal]
    by_session: dict[str, Decimal]
    call_count: int
    total_tokens: int
```

### Default Implementation

```python
class DefaultCostTracker(CostTracker):
    """Cost tracker with configurable pricing."""

    def __init__(
        self,
        pricing: PricingConfig,
        storage: CostStorage | None = None
    ):
        self._pricing = pricing
        self._storage = storage or InMemoryCostStorage()

    async def record_model_call(self, **kwargs) -> Cost:
        # Calculate cost based on pricing
        prompt_cost = (kwargs["prompt_tokens"] / 1_000_000) * self._pricing.get_prompt_price(kwargs["model"])
        completion_cost = (kwargs["completion_tokens"] / 1_000_000) * self._pricing.get_completion_price(kwargs["model"])

        total = prompt_cost + completion_cost

        cost = Cost(
            amount_usd=Decimal(str(total)),
            breakdown={
                "prompt": Decimal(str(prompt_cost)),
                "completion": Decimal(str(completion_cost))
            }
        )

        # Store
        await self._storage.record(
            cost=cost,
            metadata={
                "type": "model_call",
                "model": kwargs["model"],
                "session_id": kwargs.get("session_id"),
                "agent_id": kwargs.get("agent_id"),
                "user_id": kwargs.get("user_id"),
                "timestamp": datetime.utcnow()
            }
        )

        return cost

class PricingConfig(BaseModel):
    """LLM pricing configuration."""

    models: dict[str, ModelPricing]

    def get_prompt_price(self, model: str) -> float:
        return self.models.get(model, ModelPricing()).prompt_price_per_1m

    def get_completion_price(self, model: str) -> float:
        return self.models.get(model, ModelPricing()).completion_price_per_1m

class ModelPricing(BaseModel):
    prompt_price_per_1m: float = 0.0
    completion_price_per_1m: float = 0.0

# Default pricing (as of Nov 2025)
DEFAULT_PRICING = PricingConfig(
    models={
        "gpt-4o": ModelPricing(prompt_price_per_1m=2.50, completion_price_per_1m=10.00),
        "gpt-4o-mini": ModelPricing(prompt_price_per_1m=0.15, completion_price_per_1m=0.60),
        "claude-3-5-sonnet": ModelPricing(prompt_price_per_1m=3.00, completion_price_per_1m=15.00),
    }
)
```

### Budget Controls

```python
class BudgetController:
    """Enforce budget limits."""

    def __init__(
        self,
        cost_tracker: CostTracker,
        limits: BudgetLimits
    ):
        self._tracker = cost_tracker
        self._limits = limits

    async def check_budget(
        self,
        *,
        session_id: str | None = None,
        user_id: str | None = None
    ) -> BudgetStatus:
        """Check if budget allows more spending."""

        # Get current costs
        report = await self._tracker.get_cost(
            session_id=session_id,
            user_id=user_id
        )

        # Check limits
        if session_id and self._limits.per_session:
            if report.total_cost >= self._limits.per_session:
                return BudgetStatus(
                    allowed=False,
                    reason=f"Session budget exceeded: ${report.total_cost} >= ${self._limits.per_session}"
                )

        if user_id and self._limits.per_user_daily:
            # Check daily user limit
            daily_report = await self._tracker.get_cost(
                user_id=user_id,
                time_range=(datetime.utcnow() - timedelta(days=1), datetime.utcnow())
            )
            if daily_report.total_cost >= self._limits.per_user_daily:
                return BudgetStatus(
                    allowed=False,
                    reason=f"Daily user budget exceeded"
                )

        return BudgetStatus(allowed=True)

class BudgetLimits(BaseModel):
    per_session: Decimal | None = None
    per_user_daily: Decimal | None = None
    per_user_monthly: Decimal | None = None
    global_daily: Decimal | None = None

class BudgetStatus(BaseModel):
    allowed: bool
    reason: str | None = None
    remaining: Decimal | None = None
```

### Integration with Model Clients

```python
# Wrap existing clients
class CostTrackingClient(ChatCompletionClient):
    """Wrapper that tracks costs."""

    def __init__(
        self,
        client: ChatCompletionClient,
        cost_tracker: CostTracker,
        budget_controller: BudgetController | None = None,
        session_id: str | None = None,
        user_id: str | None = None
    ):
        self._client = client
        self._tracker = cost_tracker
        self._budget = budget_controller
        self._session_id = session_id
        self._user_id = user_id

    async def create(self, messages, **kwargs) -> CreateResult:
        # Check budget before calling
        if self._budget:
            status = await self._budget.check_budget(
                session_id=self._session_id,
                user_id=self._user_id
            )
            if not status.allowed:
                raise BudgetExceededError(status.reason)

        # Make the call
        result = await self._client.create(messages, **kwargs)

        # Track the cost
        await self._tracker.record_model_call(
            model=self._client.model_info.model,
            prompt_tokens=result.usage.prompt_tokens,
            completion_tokens=result.usage.completion_tokens,
            session_id=self._session_id,
            user_id=self._user_id
        )

        return result
```

### Cost Alerts

```python
class CostAlerter:
    """Send alerts on budget thresholds."""

    def __init__(
        self,
        cost_tracker: CostTracker,
        thresholds: list[CostThreshold],
        notifier: Notifier
    ):
        self._tracker = cost_tracker
        self._thresholds = thresholds
        self._notifier = notifier

    async def check_and_alert(self, session_id: str):
        report = await self._tracker.get_cost(session_id=session_id)

        for threshold in self._thresholds:
            if report.total_cost >= threshold.amount and not threshold.triggered:
                await self._notifier.send(
                    f"Cost alert: Session {session_id} reached ${report.total_cost} "
                    f"(threshold: ${threshold.amount})"
                )
                threshold.triggered = True

class CostThreshold(BaseModel):
    amount: Decimal
    triggered: bool = False

# Usage
alerter = CostAlerter(
    cost_tracker=tracker,
    thresholds=[
        CostThreshold(amount=Decimal("10.00")),
        CostThreshold(amount=Decimal("50.00")),
        CostThreshold(amount=Decimal("100.00"))
    ],
    notifier=EmailNotifier(email="admin@example.com")
)
```

## Example Usage

### Basic Tracking

```python
from autogen_core.cost_tracking import DefaultCostTracker, DEFAULT_PRICING
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Create tracker
tracker = DefaultCostTracker(pricing=DEFAULT_PRICING)

# Wrap client
base_client = OpenAIChatCompletionClient(model="gpt-4o")
tracked_client = CostTrackingClient(
    client=base_client,
    cost_tracker=tracker,
    session_id="user-session-123"
)

# Use normally
agent = AssistantAgent(name="assistant", model_client=tracked_client)
result = await agent.run(task="Analyze this data")

# Check cost
report = await tracker.get_cost(session_id="user-session-123")
print(f"Session cost: ${report.total_cost}")
```

### With Budget Controls

```python
# Set budget limits
limits = BudgetLimits(
    per_session=Decimal("5.00"),
    per_user_daily=Decimal("20.00")
)

budget_controller = BudgetController(
    cost_tracker=tracker,
    limits=limits
)

tracked_client = CostTrackingClient(
    client=base_client,
    cost_tracker=tracker,
    budget_controller=budget_controller,
    session_id="user-session-123",
    user_id="user-456"
)

try:
    result = await agent.run(task="Complex analysis")
except BudgetExceededError as e:
    print(f"Budget exceeded: {e}")
```

### Cost Dashboard

```python
# Get comprehensive report
report = await tracker.get_cost(
    time_range=(datetime(2025, 11, 1), datetime(2025, 11, 30))
)

print(f"Total cost: ${report.total_cost}")
print("\nBy model:")
for model, cost in report.by_model.items():
    print(f"  {model}: ${cost}")

print("\nBy agent:")
for agent, cost in report.by_agent.items():
    print(f"  {agent}: ${cost}")
```

## Implementation Plan

### Phase 1: Core Tracking (4 days)
1. Cost tracker interface
2. Default implementation
3. Pricing configuration
4. Storage backends (memory, Redis, PostgreSQL)

### Phase 2: Budget Controls (3 days)
1. Budget controller
2. Limit checking
3. Exception handling

### Phase 3: Integration (3 days)
1. Model client wrapper
2. Runtime integration
3. Agent-level tracking

### Phase 4: Alerts & Dashboard (2 days)
1. Alert system
2. Cost report generation
3. CLI for cost queries

**Total Effort:** 12 dev-days

## Backwards Compatibility

- **Purely additive**: Opt-in wrapper
- **No changes to existing code**: Wrap clients as needed
- **Graceful degradation**: Works without tracking

## Alternatives Considered

### 1. External Service

Use third-party cost tracking service.

**Rejected because:**
- Latency overhead
- Data privacy concerns
- Dependency on external service

### 2. Log-Based Analysis

Parse logs to calculate costs.

**Rejected because:**
- Not real-time
- Can't enforce budgets
- Error-prone

## Open Questions

1. **How to handle streaming costs?**
   - Track incrementally as chunks arrive
   - Final reconciliation

2. **What about tool costs?**
   - Custom pricing per tool
   - Time-based or call-based

3. **Multi-currency support?**
   - Currently USD only
   - Could add currency conversion

## Success Criteria

- [ ] Track costs with < 1ms overhead
- [ ] Budget enforcement with < 5ms latency
- [ ] 100% accurate cost attribution
- [ ] Prevent 1 case of unexpected bill in first month
- [ ] Cost reports queryable in < 100ms

## References

- [OpenAI Pricing](https://openai.com/pricing)
- [Anthropic Pricing](https://www.anthropic.com/pricing)
- Model client: [`_openai_client.py`](https://github.com/microsoft/autogen/blob/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-ext/src/autogen_ext/models/openai/_openai_client.py)
