"""Tests for the benchmark core framework."""

import json
import pytest

from autogen_bench.benchmarks import (
    Benchmark,
    BenchmarkReport,
    BenchmarkResult,
    BenchmarkSuite,
)


class TestBenchmarkResult:
    """Tests for BenchmarkResult class."""

    def test_to_dict(self, sample_benchmark_result):
        """Test conversion to dictionary."""
        result_dict = sample_benchmark_result.to_dict()

        assert result_dict["name"] == "test_benchmark"
        assert result_dict["mean"] == 0.1
        assert result_dict["p50"] == 0.095
        assert result_dict["iterations"] == 10
        assert len(result_dict["raw_values"]) == 10

    def test_from_dict(self, sample_benchmark_result):
        """Test creation from dictionary."""
        result_dict = sample_benchmark_result.to_dict()
        restored = BenchmarkResult.from_dict(result_dict)

        assert restored.name == sample_benchmark_result.name
        assert restored.mean == sample_benchmark_result.mean
        assert restored.iterations == sample_benchmark_result.iterations


class TestBenchmarkReport:
    """Tests for BenchmarkReport class."""

    def test_to_json(self, sample_benchmark_report):
        """Test conversion to JSON."""
        json_str = sample_benchmark_report.to_json()
        data = json.loads(json_str)

        assert "results" in data
        assert len(data["results"]) == 2
        assert data["timestamp"] == "2024-01-01T00:00:00"

    def test_from_json(self, sample_benchmark_report):
        """Test creation from JSON."""
        json_str = sample_benchmark_report.to_json()
        restored = BenchmarkReport.from_json(json_str)

        assert len(restored.results) == len(sample_benchmark_report.results)
        assert restored.timestamp == sample_benchmark_report.timestamp

    def test_get_result(self, sample_benchmark_report):
        """Test getting result by name."""
        result = sample_benchmark_report.get_result("test_benchmark")
        assert result is not None
        assert result.mean == 0.1

        missing = sample_benchmark_report.get_result("nonexistent")
        assert missing is None

    def test_compare(self):
        """Test comparing two reports."""
        baseline = BenchmarkReport(
            results=[
                BenchmarkResult(
                    name="bench1",
                    mean=0.1,
                    p50=0.1,
                    p95=0.1,
                    p99=0.1,
                    min=0.1,
                    max=0.1,
                    std_dev=0.0,
                    iterations=10,
                )
            ]
        )

        # 20% slower - should be a regression
        current = BenchmarkReport(
            results=[
                BenchmarkResult(
                    name="bench1",
                    mean=0.12,
                    p50=0.12,
                    p95=0.12,
                    p99=0.12,
                    min=0.12,
                    max=0.12,
                    std_dev=0.0,
                    iterations=10,
                )
            ]
        )

        comparison = current.compare(baseline, threshold=10.0)

        assert comparison["has_regressions"] is True
        assert len(comparison["regressions"]) == 1
        assert comparison["regressions"][0]["name"] == "bench1"
        assert comparison["regressions"][0]["diff_percent"] == pytest.approx(20.0)

    def test_compare_no_regression(self):
        """Test comparison with no regression."""
        baseline = BenchmarkReport(
            results=[
                BenchmarkResult(
                    name="bench1",
                    mean=0.1,
                    p50=0.1,
                    p95=0.1,
                    p99=0.1,
                    min=0.1,
                    max=0.1,
                    std_dev=0.0,
                    iterations=10,
                )
            ]
        )

        # 5% slower - within threshold
        current = BenchmarkReport(
            results=[
                BenchmarkResult(
                    name="bench1",
                    mean=0.105,
                    p50=0.105,
                    p95=0.105,
                    p99=0.105,
                    min=0.105,
                    max=0.105,
                    std_dev=0.0,
                    iterations=10,
                )
            ]
        )

        comparison = current.compare(baseline, threshold=10.0)

        assert comparison["has_regressions"] is False
        assert len(comparison["regressions"]) == 0


class TestBenchmark:
    """Tests for Benchmark class."""

    @pytest.mark.asyncio
    async def test_run(self):
        """Test running a benchmark."""
        call_count = 0

        async def test_func():
            nonlocal call_count
            call_count += 1

        benchmark = Benchmark("test", test_func)
        result = await benchmark.run(iterations=5, warmup=2)

        # 5 iterations + 2 warmup = 7 total calls
        assert call_count == 7
        assert result.name == "test"
        assert result.iterations == 5
        assert len(result.raw_values) == 5

    @pytest.mark.asyncio
    async def test_percentile_calculation(self):
        """Test percentile calculation."""
        values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

        p50 = Benchmark._percentile(values, 50)
        p95 = Benchmark._percentile(values, 95)

        assert p50 == pytest.approx(5.5)
        assert p95 == pytest.approx(9.55)


class TestBenchmarkSuite:
    """Tests for BenchmarkSuite class."""

    def test_add_benchmark(self):
        """Test adding benchmarks to suite."""
        suite = BenchmarkSuite("test_suite")

        async def func1():
            pass

        async def func2():
            pass

        suite.add("bench1", func1, "First benchmark")
        suite.add("bench2", func2, "Second benchmark")

        assert len(suite.benchmarks) == 2
        assert suite.list_benchmarks() == ["bench1", "bench2"]

    def test_decorator(self):
        """Test benchmark decorator."""
        suite = BenchmarkSuite("test_suite")

        @suite.benchmark(name="decorated_bench", description="Decorated benchmark")
        async def my_benchmark():
            pass

        assert len(suite.benchmarks) == 1
        assert suite.benchmarks[0].name == "decorated_bench"
        assert suite.benchmarks[0].description == "Decorated benchmark"

    @pytest.mark.asyncio
    async def test_run_all(self):
        """Test running all benchmarks."""
        suite = BenchmarkSuite("test_suite")

        async def func1():
            pass

        async def func2():
            pass

        suite.add("bench1", func1)
        suite.add("bench2", func2)

        report = await suite.run_all(iterations=3, warmup=1)

        assert len(report.results) == 2
        assert report.results[0].name == "bench1"
        assert report.results[1].name == "bench2"
        assert report.metadata["suite_name"] == "test_suite"

    @pytest.mark.asyncio
    async def test_run_benchmark(self):
        """Test running a specific benchmark."""
        suite = BenchmarkSuite()

        async def func1():
            pass

        suite.add("bench1", func1)

        result = await suite.run_benchmark("bench1", iterations=3)
        assert result is not None
        assert result.name == "bench1"

        # Test non-existent benchmark
        result = await suite.run_benchmark("nonexistent")
        assert result is None
