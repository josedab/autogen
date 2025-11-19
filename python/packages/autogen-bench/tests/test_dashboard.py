"""Tests for the DashboardGenerator class."""

import tempfile
from pathlib import Path

import pytest

from autogen_bench.benchmarks import BenchmarkReport, BenchmarkResult
from autogen_bench.dashboard import DashboardGenerator


class TestDashboardGenerator:
    """Tests for DashboardGenerator class."""

    def test_generate_basic_dashboard(self, sample_benchmark_report):
        """Test generating basic HTML dashboard."""
        generator = DashboardGenerator(title="Test Dashboard")
        # Force basic dashboard (no plotly)
        generator._has_plotly = False

        html = generator.generate([sample_benchmark_report])

        assert "<html>" in html
        assert "Test Dashboard" in html
        assert "test_benchmark" in html
        assert "test_benchmark_2" in html
        assert "Latency Results" in html

    def test_generate_with_comparison(self):
        """Test generating dashboard with comparison."""
        generator = DashboardGenerator()
        generator._has_plotly = False

        # Create baseline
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
            ],
            timestamp="2024-01-01T00:00:00",
        )

        # Create current (regression)
        current = BenchmarkReport(
            results=[
                BenchmarkResult(
                    name="bench1",
                    mean=0.15,
                    p50=0.15,
                    p95=0.15,
                    p99=0.15,
                    min=0.15,
                    max=0.15,
                    std_dev=0.0,
                    iterations=10,
                )
            ],
            timestamp="2024-01-02T00:00:00",
        )

        html = generator.generate([baseline, current])

        assert "Comparison" in html
        assert "regression" in html

    def test_save_dashboard(self, sample_benchmark_report):
        """Test saving dashboard to file."""
        generator = DashboardGenerator()
        generator._has_plotly = False

        with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
            filepath = f.name

        try:
            generator.save([sample_benchmark_report], filepath)

            # Verify file was created and contains content
            content = Path(filepath).read_text()
            assert "<html>" in content
            assert "test_benchmark" in content
        finally:
            Path(filepath).unlink()

    def test_empty_reports(self):
        """Test generating dashboard with empty reports list."""
        generator = DashboardGenerator()
        generator._has_plotly = False

        html = generator.generate([])

        assert "<html>" in html
        assert "N/A" in html  # timestamp should be N/A

    def test_custom_title(self):
        """Test custom dashboard title."""
        generator = DashboardGenerator(title="Custom Title")
        generator._has_plotly = False

        report = BenchmarkReport(
            results=[],
            timestamp="2024-01-01T00:00:00",
        )

        html = generator.generate([report])

        assert "Custom Title" in html

    def test_raw_data_included(self, sample_benchmark_report):
        """Test that raw data is included in dashboard."""
        generator = DashboardGenerator()
        generator._has_plotly = False

        html = generator.generate([sample_benchmark_report])

        assert "Raw Data" in html
        assert "raw_values" in html
