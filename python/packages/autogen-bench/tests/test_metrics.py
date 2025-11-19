"""Tests for the MetricsCollector class."""

import time

import pytest

from autogen_bench.metrics import MetricsCollector


class TestMetricsCollector:
    """Tests for MetricsCollector class."""

    def test_record(self):
        """Test recording metric values."""
        collector = MetricsCollector()

        collector.record("test_metric", 1.0)
        collector.record("test_metric", 2.0)
        collector.record("test_metric", 3.0)

        values = collector.get_raw_values("test_metric")
        assert values == [1.0, 2.0, 3.0]

    def test_track_latency(self):
        """Test tracking latency with context manager."""
        collector = MetricsCollector()

        with collector.track_latency("operation"):
            time.sleep(0.01)  # 10ms

        values = collector.get_raw_values("operation_latency_ms")
        assert len(values) == 1
        assert values[0] >= 10  # At least 10ms

    def test_track_with_tokens(self):
        """Test tracking with token counting."""
        collector = MetricsCollector()
        collector.set_token_count(0)

        with collector.track("operation"):
            collector.add_tokens(100)

        latency = collector.get_raw_values("operation_latency_ms")
        tokens = collector.get_raw_values("operation_tokens")

        assert len(latency) == 1
        assert len(tokens) == 1
        assert tokens[0] == 100

    def test_get_summary(self):
        """Test getting summary statistics."""
        collector = MetricsCollector()

        for i in range(10):
            collector.record("test", float(i + 1))

        summary = collector.get_summary("test")
        assert summary is not None
        assert summary.mean == 5.5
        assert summary.count == 10
        assert summary.min == 1.0
        assert summary.max == 10.0
        assert summary.total == 55.0

    def test_get_summary_nonexistent(self):
        """Test getting summary for nonexistent metric."""
        collector = MetricsCollector()
        summary = collector.get_summary("nonexistent")
        assert summary is None

    def test_report(self):
        """Test generating report."""
        collector = MetricsCollector()

        collector.record("metric1", 1.0)
        collector.record("metric1", 2.0)
        collector.record("metric2", 10.0)

        report = collector.report()

        assert "metric1" in report
        assert "metric2" in report
        assert report["metric1"]["mean"] == 1.5
        assert report["metric2"]["mean"] == 10.0

    def test_reset(self):
        """Test resetting metrics."""
        collector = MetricsCollector()

        collector.record("test", 1.0)
        collector.set_token_count(100)

        collector.reset()

        assert collector.list_metrics() == []
        assert collector._token_counter == 0

    def test_list_metrics(self):
        """Test listing metric names."""
        collector = MetricsCollector()

        collector.record("alpha", 1.0)
        collector.record("beta", 2.0)
        collector.record("gamma", 3.0)

        metrics = collector.list_metrics()
        assert set(metrics) == {"alpha", "beta", "gamma"}

    def test_to_dict(self):
        """Test exporting to dictionary."""
        collector = MetricsCollector()

        collector.record("test", 1.0)
        collector.record("test", 2.0)

        data = collector.to_dict()

        assert "report" in data
        assert "raw" in data
        assert data["raw"]["test"] == [1.0, 2.0]
        assert data["report"]["test"]["mean"] == 1.5

    def test_percentile_calculation(self):
        """Test percentile calculation."""
        values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

        p50 = MetricsCollector._percentile(values, 50)
        p95 = MetricsCollector._percentile(values, 95)

        assert p50 == pytest.approx(5.5)
        assert p95 == pytest.approx(9.55)

    def test_empty_values_percentile(self):
        """Test percentile with empty values."""
        result = MetricsCollector._percentile([], 50)
        assert result == 0.0
