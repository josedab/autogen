"""Pytest configuration for autogen-bench tests."""

import pytest


@pytest.fixture
def sample_benchmark_result():
    """Create a sample benchmark result for testing."""
    from autogen_bench.benchmarks import BenchmarkResult

    return BenchmarkResult(
        name="test_benchmark",
        mean=0.1,
        p50=0.095,
        p95=0.12,
        p99=0.15,
        min=0.08,
        max=0.18,
        std_dev=0.02,
        iterations=10,
        raw_values=[0.08, 0.09, 0.095, 0.098, 0.1, 0.1, 0.11, 0.12, 0.15, 0.18],
        metadata={"description": "Test benchmark"},
    )


@pytest.fixture
def sample_benchmark_report(sample_benchmark_result):
    """Create a sample benchmark report for testing."""
    from autogen_bench.benchmarks import BenchmarkReport, BenchmarkResult

    results = [
        sample_benchmark_result,
        BenchmarkResult(
            name="test_benchmark_2",
            mean=0.2,
            p50=0.19,
            p95=0.24,
            p99=0.28,
            min=0.15,
            max=0.3,
            std_dev=0.04,
            iterations=10,
            raw_values=[0.15, 0.18, 0.19, 0.19, 0.2, 0.21, 0.22, 0.24, 0.28, 0.3],
        ),
    ]

    return BenchmarkReport(
        results=results,
        timestamp="2024-01-01T00:00:00",
        metadata={"test": True},
    )
