# RFC-0010: Agent Testing Framework

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Create a comprehensive testing framework specifically designed for agent systems, including deterministic LLM mocks, scenario replay, agent behavior assertions, and regression testing capabilities.

## Motivation

### Current State

Testing agents is difficult:

```python
# Current approach - non-deterministic
agent = AssistantAgent(name="test", model_client=OpenAIChatCompletionClient(model="gpt-4o"))
result = await agent.run(task="Test task")
assert "expected" in result.messages[-1].content  # Flaky!
```

### Problems

1. **Non-deterministic**: LLM responses vary
2. **Expensive**: Real API calls cost money
3. **Slow**: Network latency in tests
4. **Hard to test edge cases**: Can't force specific LLM responses
5. **No regression detection**: Can't detect behavior changes
6. **Flaky tests**: Random failures

### Developer Pain

Developers spend hours debugging test failures that work on retry. Need deterministic, fast, comprehensive testing.

## Detailed Design

### Deterministic Mock Client

```python
# autogen_test_utils/mock_client.py

class DeterministicMockClient(ChatCompletionClient):
    """Deterministic LLM mock for testing."""

    def __init__(
        self,
        responses: list[str | CreateResult] | None = None,
        default_response: str = "Mock response"
    ):
        self._responses = responses or []
        self._default = default_response
        self._call_index = 0
        self.calls: list[CallRecord] = []

    async def create(
        self,
        messages: Sequence[LLMMessage],
        **kwargs
    ) -> CreateResult:
        # Record the call
        self.calls.append(CallRecord(
            messages=list(messages),
            tools=kwargs.get("tools", []),
            timestamp=datetime.utcnow()
        ))

        # Get response
        if self._call_index < len(self._responses):
            response = self._responses[self._call_index]
            self._call_index += 1
        else:
            response = self._default

        # Convert to CreateResult if string
        if isinstance(response, str):
            return CreateResult(
                content=response,
                finish_reason="stop",
                usage=RequestUsage(prompt_tokens=10, completion_tokens=20)
            )

        return response

    def reset(self):
        """Reset for next test."""
        self._call_index = 0
        self.calls = []

class CallRecord(BaseModel):
    messages: list[LLMMessage]
    tools: list
    timestamp: datetime
```

### Scenario-Based Testing

```python
# autogen_test_utils/scenarios.py

class AgentScenario:
    """Define test scenarios for agents."""

    def __init__(self, name: str):
        self.name = name
        self._steps: list[ScenarioStep] = []

    def user_says(self, message: str) -> Self:
        """Add user message."""
        self._steps.append(UserMessage(content=message))
        return self

    def expect_response(
        self,
        content: str | None = None,
        contains: str | None = None,
        tool_calls: list[str] | None = None
    ) -> Self:
        """Expect specific response."""
        self._steps.append(ExpectResponse(
            content=content,
            contains=contains,
            tool_calls=tool_calls
        ))
        return self

    def mock_llm_returns(self, response: str) -> Self:
        """Mock LLM to return specific response."""
        self._steps.append(MockLLMResponse(response))
        return self

    def mock_tool_returns(self, tool_name: str, result: Any) -> Self:
        """Mock tool to return specific result."""
        self._steps.append(MockToolResponse(tool_name, result))
        return self

    async def run(self, agent: BaseChatAgent) -> ScenarioResult:
        """Execute the scenario."""
        results = []

        for step in self._steps:
            result = await step.execute(agent)
            results.append(result)

            if isinstance(result, AssertionError):
                return ScenarioResult(
                    passed=False,
                    error=result,
                    steps=results
                )

        return ScenarioResult(passed=True, steps=results)

# Example usage
scenario = (
    AgentScenario("Weather query")
    .user_says("What's the weather in Paris?")
    .expect_response(tool_calls=["get_weather"])
    .mock_tool_returns("get_weather", {"temp": 20, "conditions": "sunny"})
    .expect_response(contains="20")
    .expect_response(contains="sunny")
)

result = await scenario.run(agent)
assert result.passed
```

### Behavior Assertions

```python
# autogen_test_utils/assertions.py

class AgentAssertions:
    """Assertions for agent behavior."""

    @staticmethod
    def assert_calls_tool(result: TaskResult, tool_name: str):
        """Assert agent called a specific tool."""
        tool_calls = [
            msg for msg in result.messages
            if isinstance(msg, ToolCallRequestEvent)
        ]

        if not any(call.tool_name == tool_name for call in tool_calls):
            raise AssertionError(f"Agent did not call tool '{tool_name}'")

    @staticmethod
    def assert_message_count(result: TaskResult, count: int):
        """Assert number of messages."""
        if len(result.messages) != count:
            raise AssertionError(
                f"Expected {count} messages, got {len(result.messages)}"
            )

    @staticmethod
    def assert_no_errors(result: TaskResult):
        """Assert no error messages."""
        errors = [
            msg for msg in result.messages
            if getattr(msg, "is_error", False)
        ]
        if errors:
            raise AssertionError(f"Agent produced errors: {errors}")

    @staticmethod
    def assert_handoff_to(result: TaskResult, target: str):
        """Assert agent handed off to specific target."""
        handoffs = [
            msg for msg in result.messages
            if isinstance(msg, HandoffMessage)
        ]

        if not any(h.target == target for h in handoffs):
            raise AssertionError(f"Agent did not handoff to '{target}'")

    @staticmethod
    def assert_response_time(result: TaskResult, max_seconds: float):
        """Assert response time under threshold."""
        duration = (result.messages[-1].timestamp - result.messages[0].timestamp).total_seconds()
        if duration > max_seconds:
            raise AssertionError(
                f"Response took {duration}s, expected < {max_seconds}s"
            )
```

### Regression Testing

```python
# autogen_test_utils/regression.py

class RegressionTester:
    """Detect behavioral regressions."""

    def __init__(self, baseline_dir: Path):
        self._baseline_dir = baseline_dir

    async def record_baseline(
        self,
        test_name: str,
        agent: BaseChatAgent,
        tasks: list[str]
    ):
        """Record baseline behavior."""
        results = []

        for task in tasks:
            result = await agent.run(task=task)
            results.append(self._serialize_result(result))

        baseline_path = self._baseline_dir / f"{test_name}.json"
        baseline_path.write_text(json.dumps(results, indent=2))

    async def check_regression(
        self,
        test_name: str,
        agent: BaseChatAgent,
        tasks: list[str],
        tolerance: float = 0.1
    ) -> RegressionReport:
        """Check for regressions against baseline."""
        baseline_path = self._baseline_dir / f"{test_name}.json"
        if not baseline_path.exists():
            raise ValueError(f"No baseline for {test_name}")

        baseline = json.loads(baseline_path.read_text())

        current_results = []
        for task in tasks:
            result = await agent.run(task=task)
            current_results.append(self._serialize_result(result))

        # Compare
        differences = []
        for i, (base, current) in enumerate(zip(baseline, current_results)):
            diff = self._compare_results(base, current)
            if diff.score < (1.0 - tolerance):
                differences.append(RegressionDifference(
                    task_index=i,
                    score=diff.score,
                    details=diff.details
                ))

        return RegressionReport(
            test_name=test_name,
            passed=len(differences) == 0,
            differences=differences
        )

    def _compare_results(self, baseline: dict, current: dict) -> Similarity:
        """Compare two results."""
        # Compare message counts
        if len(baseline["messages"]) != len(current["messages"]):
            return Similarity(score=0.5, details="Message count mismatch")

        # Compare message types
        base_types = [m["type"] for m in baseline["messages"]]
        current_types = [m["type"] for m in current["messages"]]
        if base_types != current_types:
            return Similarity(score=0.7, details="Message type mismatch")

        # Compare tool calls
        base_tools = baseline.get("tool_calls", [])
        current_tools = current.get("tool_calls", [])
        if base_tools != current_tools:
            return Similarity(score=0.8, details="Tool call mismatch")

        return Similarity(score=1.0, details="Identical")
```

### Fixture Helpers

```python
# autogen_test_utils/fixtures.py

@pytest.fixture
def mock_agent():
    """Provide mock agent for testing."""
    client = DeterministicMockClient(
        responses=["I understand", "Here's the result", "Task complete"]
    )
    return AssistantAgent(
        name="test_agent",
        model_client=client
    )

@pytest.fixture
def agent_with_tools():
    """Provide agent with mocked tools."""
    def mock_search(query: str) -> str:
        return f"Results for: {query}"

    client = DeterministicMockClient()
    return AssistantAgent(
        name="test_agent",
        model_client=client,
        tools=[FunctionTool(mock_search)]
    )

@pytest.fixture
def team_fixture():
    """Provide test team."""
    client = DeterministicMockClient()

    agent1 = AssistantAgent(name="agent1", model_client=client)
    agent2 = AssistantAgent(name="agent2", model_client=client)

    return RoundRobinGroupChat(
        participants=[agent1, agent2],
        termination_condition=MaxMessageTermination(4)
    )
```

## Example Usage

### Basic Mock Test

```python
import pytest
from autogen_test_utils import DeterministicMockClient, AgentAssertions

@pytest.mark.asyncio
async def test_agent_calls_tool():
    # Setup
    mock_client = DeterministicMockClient(
        responses=[
            CreateResult(
                content="",
                finish_reason="tool_calls",
                tool_calls=[FunctionCall(name="search", arguments='{"q":"test"}')]
            ),
            "Here are the results"
        ]
    )

    agent = AssistantAgent(
        name="test",
        model_client=mock_client,
        tools=[search_tool]
    )

    # Execute
    result = await agent.run(task="Search for test")

    # Assert
    AgentAssertions.assert_calls_tool(result, "search")
    AgentAssertions.assert_no_errors(result)
    assert "results" in result.messages[-1].content.lower()
```

### Scenario Test

```python
@pytest.mark.asyncio
async def test_weather_scenario():
    scenario = (
        AgentScenario("Weather lookup")
        .user_says("What's the weather in NYC?")
        .expect_response(tool_calls=["get_weather"])
        .mock_tool_returns("get_weather", {"temp": 72, "conditions": "clear"})
        .expect_response(contains="72")
    )

    agent = create_weather_agent()
    result = await scenario.run(agent)

    assert result.passed, f"Scenario failed: {result.error}"
```

### Regression Test

```python
@pytest.mark.asyncio
async def test_agent_regression():
    tester = RegressionTester(baseline_dir=Path("tests/baselines"))

    agent = create_production_agent()
    tasks = [
        "Summarize this document",
        "Extract key points",
        "Generate recommendations"
    ]

    # First time: record baseline
    # await tester.record_baseline("document_agent", agent, tasks)

    # Subsequent runs: check for regressions
    report = await tester.check_regression("document_agent", agent, tasks)

    assert report.passed, f"Regression detected: {report.differences}"
```

## Implementation Plan

### Phase 1: Mock Client (3 days)
1. Deterministic mock implementation
2. Call recording
3. Response patterns

### Phase 2: Scenarios (4 days)
1. Scenario DSL
2. Step execution
3. Assertion framework

### Phase 3: Regression Testing (3 days)
1. Baseline recording
2. Result comparison
3. Diff reporting

### Phase 4: Fixtures & Integration (2 days)
1. pytest fixtures
2. Documentation
3. Example tests

**Total Effort:** 12 dev-days

## Backwards Compatibility

- **Purely additive**: New testing package
- **No changes to core**: Testing utilities only
- **Optional adoption**: Use as needed

## Alternatives Considered

### 1. Use ReplayClient Only

Current replay client for all tests.

**Rejected because:**
- No scenario support
- No assertions
- Limited control

### 2. Snapshot Testing

Jest-style snapshot tests.

**Considered complementary:** Good for UI, less good for behavior.

## Open Questions

1. **How to test streaming?**
   - Mock stream chunks
   - Verify chunk sequence

2. **How to test teams?**
   - Mock each agent differently
   - Verify interaction patterns

3. **Performance benchmarks in tests?**
   - Optional performance assertions
   - Track over time

## Success Criteria

- [ ] 100% deterministic test results
- [ ] Tests run 10x faster than real API
- [ ] Zero cost for test suite
- [ ] Detect 90%+ of regressions
- [ ] 50% reduction in debugging time

## References

- Current test utils: [`autogen-test-utils/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-test-utils)
- Replay client: [`replay/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/autogen-ext/src/autogen_ext/models/replay)
