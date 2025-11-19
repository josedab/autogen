"""Command-line interface for autogen-bench."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from autogen_bench.benchmarks import BenchmarkReport
from autogen_bench.dashboard import DashboardGenerator
from autogen_bench.standard import create_standard_suite
from autogen_bench.version import __version__

__all__ = ["main"]


def run_command(args: argparse.Namespace) -> int:
    """Run benchmarks command.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code.
    """
    suite = create_standard_suite()

    if args.list:
        print("Available benchmarks:")
        for name in suite.list_benchmarks():
            print(f"  - {name}")
        return 0

    print(f"Running {len(suite.benchmarks)} benchmarks...")
    print(f"  Iterations: {args.iterations}")
    print(f"  Warmup: {args.warmup}")
    print()

    # Run benchmarks
    report = asyncio.run(suite.run_all(iterations=args.iterations, warmup=args.warmup))

    # Print results
    print("Results:")
    print("-" * 80)
    print(f"{'Benchmark':<30} {'Mean':>12} {'P95':>12} {'P99':>12}")
    print("-" * 80)

    for result in report.results:
        print(
            f"{result.name:<30} "
            f"{result.mean * 1000:>10.2f}ms "
            f"{result.p95 * 1000:>10.2f}ms "
            f"{result.p99 * 1000:>10.2f}ms"
        )

    print("-" * 80)

    # Save results
    if args.output:
        output_path = Path(args.output)
        with open(output_path, "w") as f:
            f.write(report.to_json())
        print(f"\nResults saved to: {output_path}")

    # Generate dashboard
    if args.dashboard:
        dashboard_path = Path(args.dashboard)
        generator = DashboardGenerator()
        generator.save([report], str(dashboard_path))
        print(f"Dashboard saved to: {dashboard_path}")

    return 0


def compare_command(args: argparse.Namespace) -> int:
    """Compare benchmark results command.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code.
    """
    # Load baseline
    baseline_path = Path(args.baseline)
    if not baseline_path.exists():
        print(f"Error: Baseline file not found: {baseline_path}", file=sys.stderr)
        return 1

    with open(baseline_path) as f:
        baseline = BenchmarkReport.from_json(f.read())

    # Load current
    current_path = Path(args.current)
    if not current_path.exists():
        print(f"Error: Current file not found: {current_path}", file=sys.stderr)
        return 1

    with open(current_path) as f:
        current = BenchmarkReport.from_json(f.read())

    # Compare
    comparison = current.compare(baseline, threshold=args.threshold)

    # Print comparison
    print("Performance Comparison")
    print("=" * 80)
    print(f"Threshold: {args.threshold}%")
    print()

    print(f"{'Benchmark':<30} {'Baseline':>12} {'Current':>12} {'Change':>12}")
    print("-" * 80)

    for comp in comparison["comparisons"]:
        status = " REGRESSION" if comp["is_regression"] else ""
        print(
            f"{comp['name']:<30} "
            f"{comp['baseline_mean'] * 1000:>10.2f}ms "
            f"{comp['current_mean'] * 1000:>10.2f}ms "
            f"{comp['diff_percent']:>+10.1f}%{status}"
        )

    print("-" * 80)

    # Check for regressions
    if comparison["has_regressions"]:
        print(f"\nFOUND {len(comparison['regressions'])} REGRESSION(S)!")
        for reg in comparison["regressions"]:
            print(f"  - {reg['name']}: {reg['diff_percent']:+.1f}%")
        return 1

    print("\nNo regressions detected.")
    return 0


def dashboard_command(args: argparse.Namespace) -> int:
    """Generate dashboard from results.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code.
    """
    reports = []
    for result_file in args.results:
        path = Path(result_file)
        if not path.exists():
            print(f"Error: File not found: {path}", file=sys.stderr)
            return 1

        with open(path) as f:
            report = BenchmarkReport.from_json(f.read())
            reports.append(report)

    if not reports:
        print("Error: No result files provided", file=sys.stderr)
        return 1

    generator = DashboardGenerator(title=args.title)
    output_path = Path(args.output)
    generator.save(reports, str(output_path))

    print(f"Dashboard generated: {output_path}")
    return 0


def main() -> int:
    """Main entry point for the CLI.

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(
        prog="autogen-bench",
        description="AutoGen Performance Benchmarking Tool",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Run command
    run_parser = subparsers.add_parser("run", help="Run benchmarks")
    run_parser.add_argument(
        "--iterations",
        type=int,
        default=10,
        help="Number of iterations per benchmark (default: 10)",
    )
    run_parser.add_argument(
        "--warmup",
        type=int,
        default=1,
        help="Number of warmup iterations (default: 1)",
    )
    run_parser.add_argument(
        "--output",
        "-o",
        type=str,
        help="Output file for results (JSON)",
    )
    run_parser.add_argument(
        "--dashboard",
        "-d",
        type=str,
        help="Generate HTML dashboard",
    )
    run_parser.add_argument(
        "--list",
        "-l",
        action="store_true",
        help="List available benchmarks",
    )

    # Compare command
    compare_parser = subparsers.add_parser("compare", help="Compare benchmark results")
    compare_parser.add_argument(
        "--baseline",
        "-b",
        type=str,
        required=True,
        help="Baseline results file (JSON)",
    )
    compare_parser.add_argument(
        "--current",
        "-c",
        type=str,
        required=True,
        help="Current results file (JSON)",
    )
    compare_parser.add_argument(
        "--threshold",
        "-t",
        type=float,
        default=10.0,
        help="Regression threshold percentage (default: 10)",
    )

    # Dashboard command
    dashboard_parser = subparsers.add_parser("dashboard", help="Generate dashboard")
    dashboard_parser.add_argument(
        "results",
        nargs="+",
        help="Result files to include in dashboard",
    )
    dashboard_parser.add_argument(
        "--output",
        "-o",
        type=str,
        default="dashboard.html",
        help="Output HTML file (default: dashboard.html)",
    )
    dashboard_parser.add_argument(
        "--title",
        type=str,
        default="AutoGen Performance Dashboard",
        help="Dashboard title",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        return run_command(args)
    elif args.command == "compare":
        return compare_command(args)
    elif args.command == "dashboard":
        return dashboard_command(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
