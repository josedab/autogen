"""AutoGen Performance Benchmarking Dashboard.

This package provides performance benchmarking tools for AutoGen agents,
including metrics collection, standard benchmarks, and dashboard generation.
"""

from autogen_bench.benchmarks import (
    Benchmark,
    BenchmarkReport,
    BenchmarkResult,
    BenchmarkSuite,
)
from autogen_bench.dashboard import DashboardGenerator
from autogen_bench.metrics import MetricsCollector
from autogen_bench.version import __version__

__all__ = [
    "__version__",
    "Benchmark",
    "BenchmarkResult",
    "BenchmarkReport",
    "BenchmarkSuite",
    "MetricsCollector",
    "DashboardGenerator",
]
