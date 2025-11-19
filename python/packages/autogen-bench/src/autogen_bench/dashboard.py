"""Dashboard generation for benchmark results."""

import json
from typing import Any

from autogen_bench.benchmarks import BenchmarkReport

__all__ = [
    "DashboardGenerator",
]


class DashboardGenerator:
    """Generate HTML dashboard from benchmark results."""

    def __init__(self, title: str = "AutoGen Performance Dashboard"):
        """Initialize the dashboard generator.

        Args:
            title: Title for the dashboard.
        """
        self.title = title
        self._has_plotly = False
        try:
            import plotly  # noqa: F401

            self._has_plotly = True
        except ImportError:
            pass

    def generate(self, reports: list[BenchmarkReport]) -> str:
        """Generate HTML dashboard from benchmark results.

        Args:
            reports: List of benchmark reports to visualize.

        Returns:
            HTML string for the dashboard.
        """
        if self._has_plotly:
            return self._generate_plotly_dashboard(reports)
        else:
            return self._generate_basic_dashboard(reports)

    def _generate_basic_dashboard(self, reports: list[BenchmarkReport]) -> str:
        """Generate a basic HTML dashboard without plotly.

        Args:
            reports: List of benchmark reports.

        Returns:
            HTML string.
        """
        # Build results table
        table_rows = []
        for report in reports:
            for result in report.results:
                table_rows.append(
                    f"""
                <tr>
                    <td>{result.name}</td>
                    <td>{result.mean * 1000:.2f} ms</td>
                    <td>{result.p50 * 1000:.2f} ms</td>
                    <td>{result.p95 * 1000:.2f} ms</td>
                    <td>{result.p99 * 1000:.2f} ms</td>
                    <td>{result.min * 1000:.2f} ms</td>
                    <td>{result.max * 1000:.2f} ms</td>
                    <td>{result.iterations}</td>
                </tr>
                """
                )

        # Build comparison section if multiple reports
        comparison_section = ""
        if len(reports) > 1:
            comparison = reports[-1].compare(reports[0])
            if comparison["comparisons"]:
                comparison_rows = []
                for comp in comparison["comparisons"]:
                    status = "regression" if comp["is_regression"] else "ok"
                    color = "#ff6b6b" if comp["is_regression"] else "#51cf66"
                    comparison_rows.append(
                        f"""
                    <tr>
                        <td>{comp['name']}</td>
                        <td>{comp['baseline_mean'] * 1000:.2f} ms</td>
                        <td>{comp['current_mean'] * 1000:.2f} ms</td>
                        <td style="color: {color}">{comp['diff_percent']:+.1f}%</td>
                        <td style="color: {color}">{status}</td>
                    </tr>
                    """
                    )

                comparison_section = f"""
                <h2>Comparison</h2>
                <p>Threshold: {comparison['threshold']}% |
                   Regressions: {len(comparison['regressions'])}</p>
                <table>
                    <thead>
                        <tr>
                            <th>Benchmark</th>
                            <th>Baseline</th>
                            <th>Current</th>
                            <th>Change</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(comparison_rows)}
                    </tbody>
                </table>
                """

        return f"""
<!DOCTYPE html>
<html>
<head>
    <title>{self.title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 40px;
            background: #f8f9fa;
        }}
        h1 {{
            color: #212529;
        }}
        h2 {{
            color: #495057;
            margin-top: 30px;
        }}
        table {{
            border-collapse: collapse;
            width: 100%;
            background: white;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #dee2e6;
        }}
        th {{
            background: #e9ecef;
            font-weight: 600;
        }}
        tr:hover {{
            background: #f8f9fa;
        }}
        .timestamp {{
            color: #6c757d;
            font-size: 0.9em;
        }}
    </style>
</head>
<body>
    <h1>{self.title}</h1>
    <p class="timestamp">Generated: {reports[-1].timestamp if reports else 'N/A'}</p>

    <h2>Latency Results</h2>
    <table>
        <thead>
            <tr>
                <th>Benchmark</th>
                <th>Mean</th>
                <th>P50</th>
                <th>P95</th>
                <th>P99</th>
                <th>Min</th>
                <th>Max</th>
                <th>Iterations</th>
            </tr>
        </thead>
        <tbody>
            {''.join(table_rows)}
        </tbody>
    </table>

    {comparison_section}

    <h2>Raw Data</h2>
    <pre>{json.dumps([r.to_dict() for r in reports], indent=2)}</pre>
</body>
</html>
"""

    def _generate_plotly_dashboard(self, reports: list[BenchmarkReport]) -> str:
        """Generate a plotly-based HTML dashboard.

        Args:
            reports: List of benchmark reports.

        Returns:
            HTML string with interactive charts.
        """
        import plotly.graph_objects as go
        from plotly.subplots import make_subplots

        # Create latency chart
        latency_fig = self._create_latency_chart(reports)
        latency_html = latency_fig.to_html(full_html=False, include_plotlyjs="cdn")

        # Create throughput/comparison chart if multiple reports
        comparison_html = ""
        if len(reports) > 1:
            comparison_fig = self._create_comparison_chart(reports)
            comparison_html = f"""
            <h2>Performance Comparison</h2>
            {comparison_fig.to_html(full_html=False, include_plotlyjs=False)}
            """

        # Create distribution chart
        distribution_fig = self._create_distribution_chart(reports[-1] if reports else None)
        distribution_html = distribution_fig.to_html(full_html=False, include_plotlyjs=False)

        return f"""
<!DOCTYPE html>
<html>
<head>
    <title>{self.title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 40px;
            background: #f8f9fa;
        }}
        h1 {{
            color: #212529;
        }}
        h2 {{
            color: #495057;
            margin-top: 30px;
        }}
        .chart-container {{
            background: white;
            padding: 20px;
            margin: 20px 0;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            border-radius: 4px;
        }}
        .timestamp {{
            color: #6c757d;
            font-size: 0.9em;
        }}
    </style>
</head>
<body>
    <h1>{self.title}</h1>
    <p class="timestamp">Generated: {reports[-1].timestamp if reports else 'N/A'}</p>

    <h2>Latency Overview</h2>
    <div class="chart-container">
        {latency_html}
    </div>

    {comparison_html}

    <h2>Latency Distribution</h2>
    <div class="chart-container">
        {distribution_html}
    </div>
</body>
</html>
"""

    def _create_latency_chart(self, reports: list[BenchmarkReport]) -> Any:
        """Create a latency bar chart.

        Args:
            reports: List of benchmark reports.

        Returns:
            Plotly figure.
        """
        import plotly.graph_objects as go

        if not reports:
            return go.Figure()

        report = reports[-1]
        names = [r.name for r in report.results]
        means = [r.mean * 1000 for r in report.results]
        p95s = [r.p95 * 1000 for r in report.results]

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                name="Mean",
                x=names,
                y=means,
                text=[f"{v:.2f}ms" for v in means],
                textposition="outside",
            )
        )
        fig.add_trace(
            go.Bar(
                name="P95",
                x=names,
                y=p95s,
                text=[f"{v:.2f}ms" for v in p95s],
                textposition="outside",
            )
        )

        fig.update_layout(
            title="Benchmark Latency",
            xaxis_title="Benchmark",
            yaxis_title="Latency (ms)",
            barmode="group",
        )

        return fig

    def _create_comparison_chart(self, reports: list[BenchmarkReport]) -> Any:
        """Create a comparison chart between reports.

        Args:
            reports: List of benchmark reports.

        Returns:
            Plotly figure.
        """
        import plotly.graph_objects as go

        if len(reports) < 2:
            return go.Figure()

        baseline = reports[0]
        current = reports[-1]
        comparison = current.compare(baseline)

        names = [c["name"] for c in comparison["comparisons"]]
        diffs = [c["diff_percent"] for c in comparison["comparisons"]]
        colors = ["#ff6b6b" if d > 10 else "#51cf66" if d < -5 else "#ffd43b" for d in diffs]

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=names,
                y=diffs,
                marker_color=colors,
                text=[f"{d:+.1f}%" for d in diffs],
                textposition="outside",
            )
        )

        fig.add_hline(y=10, line_dash="dash", line_color="red", annotation_text="Regression threshold")
        fig.add_hline(y=0, line_color="gray")

        fig.update_layout(
            title="Performance Change vs Baseline",
            xaxis_title="Benchmark",
            yaxis_title="Change (%)",
        )

        return fig

    def _create_distribution_chart(self, report: BenchmarkReport | None) -> Any:
        """Create a distribution box plot.

        Args:
            report: Benchmark report.

        Returns:
            Plotly figure.
        """
        import plotly.graph_objects as go

        fig = go.Figure()

        if report:
            for result in report.results:
                if result.raw_values:
                    fig.add_trace(
                        go.Box(
                            y=[v * 1000 for v in result.raw_values],
                            name=result.name,
                            boxpoints="outliers",
                        )
                    )

        fig.update_layout(
            title="Latency Distribution",
            yaxis_title="Latency (ms)",
        )

        return fig

    def save(self, reports: list[BenchmarkReport], filepath: str) -> None:
        """Generate and save dashboard to file.

        Args:
            reports: List of benchmark reports.
            filepath: Path to save the HTML file.
        """
        html = self.generate(reports)
        with open(filepath, "w") as f:
            f.write(html)
