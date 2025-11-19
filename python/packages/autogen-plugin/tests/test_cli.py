"""Tests for CLI commands."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from typer.testing import CliRunner

from autogen_plugin.cli import app


class TestCLI:
    """Tests for CLI commands."""

    @pytest.fixture
    def runner(self):
        """Create a CLI test runner."""
        return CliRunner()

    def test_help_command(self, runner):
        """Test that help command works."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "plugin" in result.stdout.lower() or "autogen" in result.stdout.lower()

    def test_install_command(self, runner):
        """Test install command."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry, patch(
            "autogen_plugin.cli.get_loader"
        ) as mock_loader:
            # Setup mocks
            registry = MagicMock()
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            loader = MagicMock()
            loader.install = AsyncMock(return_value=MagicMock())
            loader.get_spec.return_value = MagicMock(
                name="test-plugin", version="1.0.0", entry_point="test:Test"
            )
            mock_loader.return_value = loader

            result = runner.invoke(app, ["install", "test-plugin"])

            # Should complete successfully
            assert result.exit_code == 0
            loader.install.assert_called_once()

    def test_install_with_version(self, runner):
        """Test install command with specific version."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry, patch(
            "autogen_plugin.cli.get_loader"
        ) as mock_loader:
            registry = MagicMock()
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            loader = MagicMock()
            loader.install = AsyncMock(return_value=MagicMock())
            loader.get_spec.return_value = MagicMock(
                name="test-plugin", version="2.0.0", entry_point="test:Test"
            )
            mock_loader.return_value = loader

            result = runner.invoke(
                app, ["install", "test-plugin", "--version", "2.0.0"]
            )

            assert result.exit_code == 0
            # Verify version was passed
            call_args = loader.install.call_args
            assert call_args[0][1] == "2.0.0"

    def test_search_command(self, runner):
        """Test search command."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry:
            registry = MagicMock()
            registry.search = AsyncMock(
                return_value=[
                    MagicMock(
                        name="plugin-1",
                        version="1.0.0",
                        plugin_type="tool",
                        description="Test plugin 1",
                        rating=4.5,
                        downloads=100,
                    )
                ]
            )
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            result = runner.invoke(app, ["search", "test"])

            assert result.exit_code == 0
            assert "plugin-1" in result.stdout

    def test_search_no_results(self, runner):
        """Test search command with no results."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry:
            registry = MagicMock()
            registry.search = AsyncMock(return_value=[])
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            result = runner.invoke(app, ["search", "nonexistent"])

            assert result.exit_code == 0
            assert "No plugins found" in result.stdout

    def test_list_command_empty(self, runner):
        """Test list command with no installed plugins."""
        with patch("autogen_plugin.cli.get_loader") as mock_loader:
            loader = MagicMock()
            loader.list_installed.return_value = []
            mock_loader.return_value = loader

            result = runner.invoke(app, ["list"])

            assert result.exit_code == 0
            assert "No plugins installed" in result.stdout

    def test_list_command_with_plugins(self, runner):
        """Test list command with installed plugins."""
        with patch("autogen_plugin.cli.get_loader") as mock_loader:
            loader = MagicMock()
            loader.list_installed.return_value = [
                MagicMock(
                    name="plugin-1",
                    version="1.0.0",
                    plugin_type="tool",
                    author="Author",
                    entry_point="plugin1:Plugin",
                )
            ]
            mock_loader.return_value = loader

            result = runner.invoke(app, ["list"])

            assert result.exit_code == 0
            assert "plugin-1" in result.stdout

    def test_info_command(self, runner):
        """Test info command."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry:
            registry = MagicMock()
            registry.get = AsyncMock(
                return_value=MagicMock(
                    name="test-plugin",
                    version="1.0.0",
                    description="A test plugin",
                    plugin_type="tool",
                    author="Author",
                    license="MIT",
                    repository="https://github.com/test/test",
                    entry_point="test:Test",
                    autogen_version=">=0.7.5",
                    python_version=">=3.10",
                    dependencies=["requests"],
                    tags=["test"],
                    documentation_url="https://docs.test.com",
                )
            )
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            result = runner.invoke(app, ["info", "test-plugin"])

            assert result.exit_code == 0
            assert "test-plugin" in result.stdout
            assert "MIT" in result.stdout

    def test_uninstall_command(self, runner):
        """Test uninstall command."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry, patch(
            "autogen_plugin.cli.get_loader"
        ) as mock_loader:
            registry = MagicMock()
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            loader = MagicMock()
            loader.uninstall = AsyncMock(return_value=True)
            mock_loader.return_value = loader

            result = runner.invoke(app, ["uninstall", "test-plugin"])

            assert result.exit_code == 0
            assert "uninstalled" in result.stdout.lower()

    def test_check_updates_command(self, runner):
        """Test check-updates command."""
        with patch("autogen_plugin.cli.get_registry") as mock_registry, patch(
            "autogen_plugin.cli.get_loader"
        ) as mock_loader:
            registry = MagicMock()
            registry.close = AsyncMock()
            mock_registry.return_value = registry

            loader = MagicMock()
            loader.check_updates = AsyncMock(return_value={"test-plugin": "2.0.0"})
            loader.get_spec.return_value = MagicMock(version="1.0.0")
            mock_loader.return_value = loader

            result = runner.invoke(app, ["check-updates"])

            assert result.exit_code == 0
            assert "test-plugin" in result.stdout
            assert "2.0.0" in result.stdout

    def test_init_command(self, runner):
        """Test init command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = runner.invoke(
                app, ["init", tmpdir, "--name", "my-plugin", "--type", "tool"]
            )

            assert result.exit_code == 0

            # Check files were created
            plugin_dir = Path(tmpdir)
            assert (plugin_dir / "plugin.json").exists()
            assert (plugin_dir / "src" / "my_plugin" / "__init__.py").exists()
            assert (plugin_dir / "src" / "my_plugin" / "plugin.py").exists()
            assert (plugin_dir / "tests" / "test_plugin.py").exists()

            # Verify plugin.json content
            with open(plugin_dir / "plugin.json") as f:
                spec = json.load(f)
                assert spec["name"] == "my-plugin"
                assert spec["plugin_type"] == "tool"

    def test_publish_check_only(self, runner, temp_plugin_dir):
        """Test publish command with --check-only flag."""
        with patch("autogen_plugin.cli.QualityChecker") as mock_checker:
            checker = MagicMock()
            checker.check = AsyncMock(
                return_value=MagicMock(
                    passed=True,
                    checks=[
                        MagicMock(name="Metadata", passed=True, message="OK"),
                        MagicMock(name="Tests", passed=True, message="OK"),
                    ],
                    overall_score=100.0,
                )
            )
            mock_checker.return_value = checker

            result = runner.invoke(
                app, ["publish", str(temp_plugin_dir), "--check-only"]
            )

            # Should pass quality checks
            assert result.exit_code == 0
            assert "passed" in result.stdout.lower()

    def test_publish_no_token(self, runner, temp_plugin_dir):
        """Test publish command without token fails."""
        # Ensure AUTOGEN_TOKEN is not set
        import os

        env = os.environ.copy()
        if "AUTOGEN_TOKEN" in env:
            del env["AUTOGEN_TOKEN"]

        result = runner.invoke(app, ["publish", str(temp_plugin_dir)], env=env)

        assert result.exit_code == 1
        assert "token" in result.stdout.lower()
