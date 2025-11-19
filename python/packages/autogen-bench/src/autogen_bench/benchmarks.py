"""Core benchmark framework for AutoGen performance testing."""

import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Callable, Coroutine

__all__ = [
    "BenchmarkResult",
    "BenchmarkReport",
    "Benchmark",
    "BenchmarkSuite",
]


@dataclass
class BenchmarkResult:
    """Results from running a single benchmark."""

    name: str
    mean: float
    p50: float
    p95: float
    p99: float
    min: float
    max: float
    std_dev: float
    iterations: int
    raw_values: list[float] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert result to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BenchmarkResult":
        """Create result from dictionary."""
        return cls(**data)


@dataclass
class BenchmarkReport:
    """Report containing multiple benchmark results."""

    results: list[BenchmarkResult]
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert report to dictionary."""
        return {
            "results": [r.to_dict() for r in self.results],
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }

    def to_json(self) -> str:
        """Convert report to JSON string."""
        return json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BenchmarkReport":
        """Create report from dictionary."""
        return cls(
            results=[BenchmarkResult.from_dict(r) for r in data["results"]],
            timestamp=data.get("timestamp", ""),
            metadata=data.get("metadata", {}),
        )

    @classmethod
    def from_json(cls, json_str: str) -> "BenchmarkReport":
        """Create report from JSON string."""
        return cls.from_dict(json.loads(json_str))

    def get_result(self, name: str) -> BenchmarkResult | None:
        """Get result by benchmark name."""
        for result in self.results:
            if result.name == name:
                return result
        return None

    def compare(self, other: "BenchmarkReport", threshold: float = 10.0) -> dict[str, Any]:
        """Compare this report with another report.

        Args:
            other: The baseline report to compare against.
            threshold: Regression threshold percentage.

        Returns:
            Dictionary with comparison results including regressions.
        """
        comparisons = []
        regressions = []

        for result in self.results:
            baseline = other.get_result(result.name)
            if baseline:
                diff_percent = ((result.mean - baseline.mean) / baseline.mean) * 100
                comparison = {
                    "name": result.name,
                    "current_mean": result.mean,
                    "baseline_mean": baseline.mean,
                    "diff_percent": diff_percent,
                    "is_regression": diff_percent > threshold,
                }
                comparisons.append(comparison)
                if diff_percent > threshold:
                    regressions.append(comparison)

        return {
            "comparisons": comparisons,
            "regressions": regressions,
            "has_regressions": len(regressions) > 0,
            "threshold": threshold,
        }


class Benchmark:
    """A single benchmark to run."""

    def __init__(
        self,
        name: str,
        func: Callable[[], Coroutine[Any, Any, Any]],
        description: str = "",
    ):
        """Initialize a benchmark.

        Args:
            name: Name of the benchmark.
            func: Async function to benchmark.
            description: Optional description of the benchmark.
        """
        self.name = name
        self.func = func
        self.description = description

    @staticmethod
    def _percentile(values: list[float], percentile: float) -> float:
        """Calculate percentile of values."""
        if not values:
            return 0.0
        sorted_values = sorted(values)
        k = (len(sorted_values) - 1) * percentile / 100
        f = int(k)
        c = f + 1 if f + 1 < len(sorted_values) else f
        if f == c:
            return sorted_values[int(k)]
        d0 = sorted_values[f] * (c - k)
        d1 = sorted_values[c] * (k - f)
        return d0 + d1

    async def run(self, iterations: int = 10, warmup: int = 1) -> BenchmarkResult:
        """Run the benchmark and collect metrics.

        Args:
            iterations: Number of iterations to run.
            warmup: Number of warmup iterations (not counted).

        Returns:
            BenchmarkResult with collected metrics.
        """
        # Warmup runs
        for _ in range(warmup):
            await self.func()

        # Actual benchmark runs
        metrics: list[float] = []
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
            min=min(metrics),
            max=max(metrics),
            std_dev=statistics.stdev(metrics) if len(metrics) > 1 else 0.0,
            iterations=iterations,
            raw_values=metrics,
            metadata={"description": self.description},
        )


class BenchmarkSuite:
    """Collection of performance benchmarks."""

    def __init__(self, name: str = "default"):
        """Initialize a benchmark suite.

        Args:
            name: Name of the suite.
        """
        self.name = name
        self.benchmarks: list[Benchmark] = []

    def add(
        self,
        name: str,
        func: Callable[[], Coroutine[Any, Any, Any]],
        description: str = "",
    ) -> None:
        """Register a benchmark.

        Args:
            name: Name of the benchmark.
            func: Async function to benchmark.
            description: Optional description.
        """
        self.benchmarks.append(Benchmark(name, func, description))

    def benchmark(
        self, name: str | None = None, description: str = ""
    ) -> Callable[[Callable[[], Coroutine[Any, Any, Any]]], Callable[[], Coroutine[Any, Any, Any]]]:
        """Decorator to register a benchmark function.

        Args:
            name: Optional name for the benchmark (defaults to function name).
            description: Optional description.

        Returns:
            Decorator function.
        """

        def decorator(
            func: Callable[[], Coroutine[Any, Any, Any]],
        ) -> Callable[[], Coroutine[Any, Any, Any]]:
            benchmark_name = name or func.__name__
            self.add(benchmark_name, func, description)
            return func

        return decorator

    async def run_all(
        self,
        iterations: int = 10,
        warmup: int = 1,
    ) -> BenchmarkReport:
        """Run all benchmarks and collect metrics.

        Args:
            iterations: Number of iterations per benchmark.
            warmup: Number of warmup iterations.

        Returns:
            BenchmarkReport with all results.
        """
        results: list[BenchmarkResult] = []
        for benchmark in self.benchmarks:
            result = await benchmark.run(iterations=iterations, warmup=warmup)
            results.append(result)
        return BenchmarkReport(
            results=results,
            metadata={"suite_name": self.name, "iterations": iterations, "warmup": warmup},
        )

    async def run_benchmark(
        self,
        name: str,
        iterations: int = 10,
        warmup: int = 1,
    ) -> BenchmarkResult | None:
        """Run a specific benchmark by name.

        Args:
            name: Name of the benchmark to run.
            iterations: Number of iterations.
            warmup: Number of warmup iterations.

        Returns:
            BenchmarkResult or None if benchmark not found.
        """
        for benchmark in self.benchmarks:
            if benchmark.name == name:
                return await benchmark.run(iterations=iterations, warmup=warmup)
        return None

    def list_benchmarks(self) -> list[str]:
        """List all registered benchmark names."""
        return [b.name for b in self.benchmarks]
