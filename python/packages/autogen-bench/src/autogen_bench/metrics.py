"""Metrics collection for AutoGen benchmarks."""

import statistics
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generator

__all__ = [
    "MetricsCollector",
    "MetricsSummary",
]


@dataclass
class MetricsSummary:
    """Summary statistics for a metric."""

    mean: float
    p50: float
    p95: float
    p99: float
    min: float
    max: float
    count: int
    total: float

    def to_dict(self) -> dict[str, float | int]:
        """Convert to dictionary."""
        return {
            "mean": self.mean,
            "p50": self.p50,
            "p95": self.p95,
            "p99": self.p99,
            "min": self.min,
            "max": self.max,
            "count": self.count,
            "total": self.total,
        }


class MetricsCollector:
    """Collect and aggregate metrics during benchmarks."""

    def __init__(self) -> None:
        """Initialize the metrics collector."""
        self._metrics: dict[str, list[float]] = defaultdict(list)
        self._token_counter: int = 0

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

    def _get_token_count(self) -> int:
        """Get current token count (placeholder for actual implementation)."""
        return self._token_counter

    def set_token_count(self, count: int) -> None:
        """Set current token count for tracking.

        Args:
            count: Current token count.
        """
        self._token_counter = count

    def add_tokens(self, tokens: int) -> None:
        """Add tokens to the counter.

        Args:
            tokens: Number of tokens to add.
        """
        self._token_counter += tokens

    def record(self, name: str, value: float) -> None:
        """Record a single metric value.

        Args:
            name: Name of the metric.
            value: Value to record.
        """
        self._metrics[name].append(value)

    @contextmanager
    def track(self, name: str) -> Generator[None, None, None]:
        """Context manager to track latency and tokens for an operation.

        Args:
            name: Name of the operation to track.

        Yields:
            None
        """
        start = time.perf_counter()
        tokens_start = self._get_token_count()
        try:
            yield
        finally:
            duration = time.perf_counter() - start
            tokens = self._get_token_count() - tokens_start
            self._metrics[f"{name}_latency_ms"].append(duration * 1000)
            if tokens > 0:
                self._metrics[f"{name}_tokens"].append(tokens)

    @contextmanager
    def track_latency(self, name: str) -> Generator[None, None, None]:
        """Context manager to track only latency for an operation.

        Args:
            name: Name of the operation to track.

        Yields:
            None
        """
        start = time.perf_counter()
        try:
            yield
        finally:
            duration = time.perf_counter() - start
            self._metrics[f"{name}_latency_ms"].append(duration * 1000)

    def get_summary(self, name: str) -> MetricsSummary | None:
        """Get summary statistics for a specific metric.

        Args:
            name: Name of the metric.

        Returns:
            MetricsSummary or None if metric doesn't exist.
        """
        values = self._metrics.get(name)
        if not values:
            return None

        return MetricsSummary(
            mean=statistics.mean(values),
            p50=statistics.median(values),
            p95=self._percentile(values, 95),
            p99=self._percentile(values, 99),
            min=min(values),
            max=max(values),
            count=len(values),
            total=sum(values),
        )

    def report(self) -> dict[str, dict[str, float | int]]:
        """Generate a report of all collected metrics.

        Returns:
            Dictionary mapping metric names to their summary statistics.
        """
        result: dict[str, dict[str, float | int]] = {}
        for name, values in self._metrics.items():
            if not values:
                continue
            result[name] = {
                "mean": statistics.mean(values),
                "p50": statistics.median(values),
                "p95": self._percentile(values, 95),
                "p99": self._percentile(values, 99),
                "min": min(values),
                "max": max(values),
                "count": len(values),
                "total": sum(values),
            }
        return result

    def reset(self) -> None:
        """Reset all collected metrics."""
        self._metrics.clear()
        self._token_counter = 0

    def get_raw_values(self, name: str) -> list[float]:
        """Get raw values for a specific metric.

        Args:
            name: Name of the metric.

        Returns:
            List of recorded values.
        """
        return self._metrics.get(name, []).copy()

    def list_metrics(self) -> list[str]:
        """List all collected metric names.

        Returns:
            List of metric names.
        """
        return list(self._metrics.keys())

    def to_dict(self) -> dict[str, Any]:
        """Export all metrics data.

        Returns:
            Dictionary with all metrics and their values.
        """
        return {
            "report": self.report(),
            "raw": {name: values for name, values in self._metrics.items()},
        }
