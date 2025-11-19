"""CLI commands for AutoGen Plugin Marketplace."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from .loader import PluginLoader, get_loader
from .quality import QualityChecker
from .registry import PluginRegistry, get_registry
from .spec import PluginSpec

app = typer.Typer(
    name="autogen-plugin",
    help="Manage AutoGen plugins from the marketplace.",
    no_args_is_help=True,
)

console = Console()


def _run_async(coro):
    """Run an async coroutine."""
    return asyncio.run(coro)


@app.command()
def install(
    name: str = typer.Argument(..., help="Name of the plugin to install"),
    version: str = typer.Option("latest", "--version", "-v", help="Plugin version"),
    upgrade: bool = typer.Option(False, "--upgrade", "-U", help="Upgrade if already installed"),
):
    """Install a plugin from the marketplace."""

    async def _install():
        registry = get_registry()
        loader = get_loader(registry)

        try:
            console.print(f"[blue]Installing {name}@{version}...[/blue]")
            plugin_class = await loader.install(name, version, upgrade=upgrade)
            spec = loader.get_spec(name)
            console.print(
                f"[green]Successfully installed {spec.name}@{spec.version}[/green]"
            )
            console.print(f"Entry point: [cyan]{spec.entry_point}[/cyan]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
            raise typer.Exit(1)
        finally:
            await registry.close()

    _run_async(_install())


@app.command()
def uninstall(
    name: str = typer.Argument(..., help="Name of the plugin to uninstall"),
):
    """Uninstall a plugin."""

    async def _uninstall():
        registry = get_registry()
        loader = get_loader(registry)

        try:
            if await loader.uninstall(name):
                console.print(f"[green]Successfully uninstalled {name}[/green]")
            else:
                console.print(f"[yellow]Plugin {name} is not installed[/yellow]")
        finally:
            await registry.close()

    _run_async(_uninstall())


@app.command()
def search(
    query: str = typer.Argument("", help="Search query"),
    plugin_type: Optional[str] = typer.Option(
        None, "--type", "-t", help="Filter by plugin type"
    ),
    tags: Optional[str] = typer.Option(
        None, "--tags", help="Filter by tags (comma-separated)"
    ),
    author: Optional[str] = typer.Option(None, "--author", "-a", help="Filter by author"),
    sort: str = typer.Option(
        "relevance", "--sort", "-s", help="Sort by: relevance, downloads, rating, updated"
    ),
    limit: int = typer.Option(20, "--limit", "-l", help="Maximum number of results"),
):
    """Search for plugins in the marketplace."""

    async def _search():
        registry = get_registry()

        try:
            tag_list = tags.split(",") if tags else None
            results = await registry.search(
                query=query,
                plugin_type=plugin_type,
                tags=tag_list,
                author=author,
                sort_by=sort,
                per_page=limit,
            )

            if not results:
                console.print("[yellow]No plugins found matching your search.[/yellow]")
                return

            table = Table(title=f"Found {len(results)} plugins")
            table.add_column("Name", style="cyan", no_wrap=True)
            table.add_column("Version", style="green")
            table.add_column("Type", style="blue")
            table.add_column("Description")
            table.add_column("Rating", justify="right")
            table.add_column("Downloads", justify="right")

            for plugin in results:
                rating_str = f"{plugin.rating:.1f}" if plugin.rating > 0 else "-"
                downloads_str = _format_number(plugin.downloads)
                table.add_row(
                    plugin.name,
                    plugin.version,
                    plugin.plugin_type,
                    plugin.description[:50] + "..." if len(plugin.description) > 50 else plugin.description,
                    rating_str,
                    downloads_str,
                )

            console.print(table)
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
            raise typer.Exit(1)
        finally:
            await registry.close()

    _run_async(_search())


@app.command("list")
def list_plugins():
    """List installed plugins."""
    loader = get_loader()
    plugins = loader.list_installed()

    if not plugins:
        console.print("[yellow]No plugins installed.[/yellow]")
        return

    table = Table(title=f"{len(plugins)} installed plugins")
    table.add_column("Name", style="cyan", no_wrap=True)
    table.add_column("Version", style="green")
    table.add_column("Type", style="blue")
    table.add_column("Author")
    table.add_column("Entry Point")

    for plugin in plugins:
        table.add_row(
            plugin.name,
            plugin.version,
            plugin.plugin_type,
            plugin.author,
            plugin.entry_point,
        )

    console.print(table)


@app.command()
def info(
    name: str = typer.Argument(..., help="Name of the plugin"),
    version: str = typer.Option("latest", "--version", "-v", help="Plugin version"),
):
    """Show detailed information about a plugin."""

    async def _info():
        registry = get_registry()

        try:
            spec = await registry.get(name, version)

            console.print(f"\n[bold cyan]{spec.name}[/bold cyan] v{spec.version}")
            console.print(f"[dim]{spec.description}[/dim]\n")

            console.print(f"[bold]Type:[/bold] {spec.plugin_type}")
            console.print(f"[bold]Author:[/bold] {spec.author}")
            console.print(f"[bold]License:[/bold] {spec.license}")
            console.print(f"[bold]Repository:[/bold] {spec.repository}")
            console.print(f"[bold]Entry Point:[/bold] {spec.entry_point}")

            console.print(f"\n[bold]Requirements:[/bold]")
            console.print(f"  AutoGen: {spec.autogen_version}")
            console.print(f"  Python: {spec.python_version}")

            if spec.dependencies:
                console.print(f"\n[bold]Dependencies:[/bold]")
                for dep in spec.dependencies:
                    console.print(f"  - {dep}")

            if spec.tags:
                console.print(f"\n[bold]Tags:[/bold] {', '.join(spec.tags)}")

            if spec.documentation_url:
                console.print(f"\n[bold]Documentation:[/bold] {spec.documentation_url}")

        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
            raise typer.Exit(1)
        finally:
            await registry.close()

    _run_async(_info())


@app.command()
def publish(
    path: Path = typer.Argument(
        ..., help="Path to plugin directory containing plugin.json or pyproject.toml"
    ),
    token: Optional[str] = typer.Option(
        None, "--token", "-t", envvar="AUTOGEN_TOKEN", help="Authentication token"
    ),
    check_only: bool = typer.Option(
        False, "--check-only", "-c", help="Only run quality checks, don't publish"
    ),
):
    """Publish a plugin to the marketplace."""

    async def _publish():
        if not token and not check_only:
            console.print(
                "[red]Error: Authentication token required. Set AUTOGEN_TOKEN or use --token[/red]"
            )
            raise typer.Exit(1)

        # Load plugin spec
        spec_path = path / "plugin.json"
        if not spec_path.exists():
            console.print(f"[red]Error: plugin.json not found in {path}[/red]")
            raise typer.Exit(1)

        try:
            import json

            with open(spec_path) as f:
                spec_data = json.load(f)
            spec = PluginSpec.model_validate(spec_data)
        except Exception as e:
            console.print(f"[red]Error loading plugin.json: {e}[/red]")
            raise typer.Exit(1)

        # Run quality checks
        console.print("[blue]Running quality checks...[/blue]")
        checker = QualityChecker()
        report = await checker.check(spec, path)

        # Display results
        for check in report.checks:
            status = "[green]PASS[/green]" if check.passed else "[red]FAIL[/red]"
            console.print(f"  {status} {check.name}")
            if check.message and not check.passed:
                console.print(f"       [dim]{check.message}[/dim]")

        console.print(f"\n[bold]Overall Score:[/bold] {report.overall_score:.1f}/100")

        if not report.passed:
            console.print(
                "\n[red]Quality checks failed. Fix the issues above before publishing.[/red]"
            )
            raise typer.Exit(1)

        if check_only:
            console.print("\n[green]Quality checks passed![/green]")
            return

        # Publish to registry
        registry = get_registry()
        try:
            console.print(f"\n[blue]Publishing {spec.name}@{spec.version}...[/blue]")
            result = await registry.publish(spec, token)
            console.print(
                f"[green]Successfully published {spec.name}@{spec.version}[/green]"
            )
        except Exception as e:
            console.print(f"[red]Error publishing: {e}[/red]")
            raise typer.Exit(1)
        finally:
            await registry.close()

    _run_async(_publish())


@app.command()
def check_updates():
    """Check for updates to installed plugins."""

    async def _check_updates():
        registry = get_registry()
        loader = get_loader(registry)

        try:
            updates = await loader.check_updates()

            if not updates:
                console.print("[green]All plugins are up to date![/green]")
                return

            table = Table(title="Available Updates")
            table.add_column("Plugin", style="cyan")
            table.add_column("Current", style="yellow")
            table.add_column("Latest", style="green")

            for name, latest_version in updates.items():
                current_version = loader.get_spec(name).version
                table.add_row(name, current_version, latest_version)

            console.print(table)
            console.print(
                f"\n[dim]Run 'autogen-plugin install -U <name>' to update[/dim]"
            )
        finally:
            await registry.close()

    _run_async(_check_updates())


@app.command()
def init(
    path: Path = typer.Argument(".", help="Directory to initialize"),
    name: str = typer.Option(..., "--name", "-n", help="Plugin name"),
    plugin_type: str = typer.Option(
        "tool",
        "--type",
        "-t",
        help="Plugin type: agent, tool, memory, model, integration",
    ),
):
    """Initialize a new plugin project."""
    import json

    path = path.resolve()
    path.mkdir(parents=True, exist_ok=True)

    # Create plugin.json
    spec = PluginSpec(
        name=name,
        version="0.1.0",
        description="A new AutoGen plugin",
        author=os.environ.get("USER", "author"),
        license="MIT",
        repository="https://github.com/author/" + name,
        plugin_type=plugin_type,
        autogen_version=">=0.7.5",
        python_version=">=3.10",
        dependencies=[],
        entry_point=f"{name.replace('-', '_')}:Plugin",
        tags=[],
    )

    spec_path = path / "plugin.json"
    with open(spec_path, "w") as f:
        json.dump(spec.model_dump(), f, indent=2)

    # Create source directory
    src_dir = path / "src" / name.replace("-", "_")
    src_dir.mkdir(parents=True, exist_ok=True)

    # Create __init__.py
    init_file = src_dir / "__init__.py"
    init_content = f'''"""
{name} - A new AutoGen plugin.
"""

__version__ = "0.1.0"

from .plugin import Plugin

__all__ = ["Plugin"]
'''
    with open(init_file, "w") as f:
        f.write(init_content)

    # Create plugin.py
    plugin_file = src_dir / "plugin.py"
    plugin_content = f'''"""Main plugin implementation."""

from autogen_core import CancellationToken


class Plugin:
    """Main plugin class.

    TODO: Implement your plugin logic here.
    """

    def __init__(self):
        """Initialize the plugin."""
        pass
'''
    with open(plugin_file, "w") as f:
        f.write(plugin_content)

    # Create tests directory
    tests_dir = path / "tests"
    tests_dir.mkdir(exist_ok=True)

    test_file = tests_dir / "test_plugin.py"
    test_content = f'''"""Tests for {name} plugin."""

import pytest
from {name.replace("-", "_")} import Plugin


def test_plugin_init():
    """Test plugin initialization."""
    plugin = Plugin()
    assert plugin is not None
'''
    with open(test_file, "w") as f:
        f.write(test_content)

    console.print(f"[green]Initialized plugin project in {path}[/green]")
    console.print(f"\nCreated files:")
    console.print(f"  - plugin.json")
    console.print(f"  - src/{name.replace('-', '_')}/__init__.py")
    console.print(f"  - src/{name.replace('-', '_')}/plugin.py")
    console.print(f"  - tests/test_plugin.py")
    console.print(f"\n[dim]Edit plugin.json and implement your plugin in src/[/dim]")


def _format_number(n: int) -> str:
    """Format a number with K/M suffix."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


if __name__ == "__main__":
    app()
