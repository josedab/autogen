"""Tests for the standard benchmarks."""

import pytest

from autogen_bench.standard import create_standard_suite, get_standard_suite


class TestStandardBenchmarks:
    """Tests for standard benchmark suite."""

    def test_create_standard_suite(self):
        """Test creating standard suite without model client."""
        suite = create_standard_suite()

        # Should have non-LLM benchmarks
        benchmark_names = suite.list_benchmarks()
        assert "message_throughput" in benchmark_names
        assert "runtime_lifecycle" in benchmark_names
        assert "agent_registration" in benchmark_names

        # Should NOT have LLM benchmarks without model client
        assert "single_agent_simple" not in benchmark_names

    def test_get_standard_suite(self):
        """Test getting global standard suite."""
        suite1 = get_standard_suite()
        suite2 = get_standard_suite()

        # Should return same instance
        assert suite1 is suite2

    @pytest.mark.asyncio
    async def test_run_message_throughput(self):
        """Test running message throughput benchmark."""
        suite = create_standard_suite()
        result = await suite.run_benchmark("message_throughput", iterations=1, warmup=0)

        assert result is not None
        assert result.name == "message_throughput"
        assert result.mean > 0

    @pytest.mark.asyncio
    async def test_run_runtime_lifecycle(self):
        """Test running runtime lifecycle benchmark."""
        suite = create_standard_suite()
        result = await suite.run_benchmark("runtime_lifecycle", iterations=1, warmup=0)

        assert result is not None
        assert result.name == "runtime_lifecycle"
        assert result.mean > 0

    @pytest.mark.asyncio
    async def test_run_agent_registration(self):
        """Test running agent registration benchmark."""
        suite = create_standard_suite()
        result = await suite.run_benchmark("agent_registration", iterations=1, warmup=0)

        assert result is not None
        assert result.name == "agent_registration"
        assert result.mean > 0

    @pytest.mark.asyncio
    async def test_run_all_non_llm_benchmarks(self):
        """Test running all non-LLM benchmarks."""
        suite = create_standard_suite()
        report = await suite.run_all(iterations=2, warmup=0)

        assert len(report.results) >= 3
        assert all(r.iterations == 2 for r in report.results)
