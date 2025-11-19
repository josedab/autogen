# RFC-0006: Performance Benchmarking Dashboard

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Create a performance benchmarking system that continuously measures and visualizes agent performance metrics. This enables data-driven optimization and regression detection.

## Motivation

### Current State

AutoGen has `agbench` for task benchmarking (HumanEval, etc.), but lacks:
- Runtime performance metrics
- Latency tracking
- Cost monitoring
- Performance regression detection

### Problems

1. **No baseline data**: Don't know normal performance
2. **No regression detection**: Slowdowns discovered in production
3. **No cost tracking**: LLM costs not monitored
4. **No optimization guidance**: Don't know where to optimize

## Detailed Design

### Benchmark Suite

```python
# autogen_bench/benchmarks.py

class BenchmarkSuite:
    """Collection of performance benchmarks."""

    def __init__(self):
        self.benchmarks = []

    def add(self, name: str, func: Callable):
        """Register a benchmark."""
        self.benchmarks.append(Benchmark(name, func))

    async def run_all(self) -> BenchmarkReport:
        """Run all benchmarks and collect metrics."""
        results = []
        for benchmark in self.benchmarks:
            result = await benchmark.run()
            results.append(result)
        return BenchmarkReport(results)

class Benchmark:
    async def run(self, iterations: int = 10) -> BenchmarkResult:
        metrics = []
        for _ in range(iterations):
            start = time.perf_counter()
            await self.func()
            duration = time.perf_counter() - start
            metrics.append(duration)

        return BenchmarkResult(
            name=self.name,
            mean=statistics.mean(metrics),
            p50=statistics.median(metrics),
            p95=self._percentile(metrics, 95),
            p99=self._percentile(metrics, 99),
            iterations=iterations
        )
```

### Standard Benchmarks

```python
# autogen_bench/standard.py

async def benchmark_single_agent_simple():
    """Simple single-turn agent response."""
    agent = AssistantAgent(name="test", model_client=client)
    await agent.run(task="What is 2+2?")

async def benchmark_single_agent_tools():
    """Agent with tool calls."""
    agent = AssistantAgent(
        name="test",
        model_client=client,
        tools=[calculator]
    )
    await agent.run(task="Calculate 42 * 17")

async def benchmark_team_round_robin():
    """Three-agent round robin team."""
    team = RoundRobinGroupChat(
        participants=[agent1, agent2, agent3],
        termination_condition=MaxMessageTermination(6)
    )
    await team.run(task="Discuss topic X")

async def benchmark_message_throughput():
    """Raw message throughput without LLM."""
    runtime = SingleThreadedAgentRuntime()
    # Register echo agents
    # Send 1000 messages
```

### Metrics Collection

```python
class MetricsCollector:
    """Collect and aggregate metrics during benchmarks."""

    def __init__(self):
        self._metrics = defaultdict(list)

    @contextmanager
    def track(self, name: str):
        start = time.perf_counter()
        tokens_start = self._get_token_count()
        try:
            yield
        finally:
            duration = time.perf_counter() - start
            tokens = self._get_token_count() - tokens_start
            self._metrics[f"{name}_latency_ms"].append(duration * 1000)
            self._metrics[f"{name}_tokens"].append(tokens)

    def report(self) -> dict:
        return {
            name: {
                "mean": statistics.mean(values),
                "p95": self._percentile(values, 95),
                "count": len(values)
            }
            for name, values in self._metrics.items()
        }
```

### Dashboard Output

```python
class DashboardGenerator:
    """Generate HTML dashboard from benchmark results."""

    def generate(self, results: list[BenchmarkReport]) -> str:
        # Generate charts with plotly
        latency_chart = self._latency_chart(results)
        throughput_chart = self._throughput_chart(results)
        cost_chart = self._cost_chart(results)

        return f"""
        <html>
        <head><title>AutoGen Performance Dashboard</title></head>
        <body>
            <h1>Performance Benchmarks</h1>
            <h2>Latency</h2>
            {latency_chart}
            <h2>Throughput</h2>
            {throughput_chart}
            <h2>Token Usage</h2>
            {cost_chart}
        </body>
        </html>
        """
```

### CI Integration

```yaml
# .github/workflows/benchmarks.yml
name: Performance Benchmarks

on:
  push:
    branches: [main]
  schedule:
    - cron: '0 0 * * *'  # Daily

jobs:
  benchmark:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Run benchmarks
        run: |
          python -m autogen_bench run --output results.json

      - name: Check regression
        run: |
          python -m autogen_bench compare \
            --baseline main-baseline.json \
            --current results.json \
            --threshold 10  # 10% regression threshold

      - name: Upload dashboard
        uses: actions/upload-artifact@v4
        with:
          name: benchmark-dashboard
          path: dashboard.html
```

## Implementation Plan

### Phase 1: Core Framework (4 days)
1. Benchmark suite infrastructure
2. Metrics collection
3. Result aggregation

### Phase 2: Standard Benchmarks (4 days)
1. Single agent benchmarks
2. Team benchmarks
3. Throughput benchmarks

### Phase 3: Dashboard & CI (4 days)
1. Dashboard generation
2. CI workflow
3. Regression detection

**Total Effort:** 12 dev-days

## Backwards Compatibility

- **Purely additive**: No changes to existing code
- **Optional package**: Benchmarks in separate package

## Success Criteria

- [ ] Standard benchmarks for common patterns
- [ ] HTML dashboard with charts
- [ ] CI integration with regression detection
- [ ] 10% regression threshold alerts
- [ ] Historical trend tracking

## References

- Current agbench: [`agbench/`](https://github.com/microsoft/autogen/tree/13e144e5476a76ca0d76bf4f07a6401d133a03ed/python/packages/agbench)
- [pytest-benchmark](https://pytest-benchmark.readthedocs.io/)
