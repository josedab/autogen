# AutoGen Bench

Performance benchmarking dashboard for AutoGen agents.

## Features

- **Benchmark Suite**: Framework for defining and running performance benchmarks
- **Metrics Collection**: Collect latency, throughput, and token usage metrics
- **Standard Benchmarks**: Pre-built benchmarks for common AutoGen patterns
- **Dashboard Generation**: HTML dashboard with charts and comparison
- **CI Integration**: GitHub Actions workflow for regression detection

## Installation

```bash
pip install autogen-bench
```

For dashboard visualization features:

```bash
pip install autogen-bench[dashboard]
```

## Usage

### Running Benchmarks

```bash
# List available benchmarks
autogen-bench run --list

# Run all benchmarks
autogen-bench run --output results.json --dashboard dashboard.html

# Run with custom iterations
autogen-bench run --iterations 20 --warmup 2 --output results.json
```

### Comparing Results

```bash
# Compare against baseline
autogen-bench compare --baseline baseline.json --current results.json --threshold 10
```

### Generating Dashboard

```bash
# Generate dashboard from multiple results
autogen-bench dashboard results1.json results2.json --output dashboard.html
```

### Python API

```python
import asyncio
from autogen_bench import BenchmarkSuite, MetricsCollector, DashboardGenerator

# Create a custom benchmark suite
suite = BenchmarkSuite("my_benchmarks")

@suite.benchmark(name="my_test", description="Test benchmark")
async def my_benchmark():
    # Your benchmark code here
    pass

# Run benchmarks
report = asyncio.run(suite.run_all(iterations=10, warmup=1))

# Generate dashboard
generator = DashboardGenerator()
generator.save([report], "dashboard.html")
```

### Using MetricsCollector

```python
from autogen_bench import MetricsCollector

collector = MetricsCollector()

# Track operation latency
with collector.track_latency("operation"):
    # Your operation here
    pass

# Get report
report = collector.report()
print(report)
```

## Standard Benchmarks

The following standard benchmarks are included:

- **message_throughput**: Raw message throughput without LLM (100 messages)
- **runtime_lifecycle**: Runtime startup and shutdown time
- **agent_registration**: Register 10 agents

With a model client provided:

- **single_agent_simple**: Simple single-turn agent response
- **single_agent_tools**: Agent with tool calls
- **team_round_robin**: Three-agent round robin team

## CI Integration

The package includes a GitHub Actions workflow for continuous benchmarking:

```yaml
# Runs on:
# - Push to main
# - PRs affecting benchmark-related packages
# - Daily at midnight UTC

# Features:
# - Automatic regression detection
# - Dashboard artifact upload
# - PR comments on regression
```

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev,dashboard]"

# Run tests
pytest

# Run a specific test
pytest tests/test_benchmarks.py -v
```

## License

MIT License
