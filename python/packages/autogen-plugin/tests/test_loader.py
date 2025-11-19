"""Tests for plugin loader."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from autogen_plugin import (
    PluginLoader,
    PluginNotInstalledError,
    PluginRegistry,
    PluginSpec,
    get_loader,
)
from autogen_plugin.loader import PluginInstallError, PluginLoadError


class TestPluginLoader:
    """Tests for PluginLoader class."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for plugin storage."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def mock_registry(self):
        """Create a mock registry."""
        registry = MagicMock(spec=PluginRegistry)
        registry.get = AsyncMock()
        registry.close = AsyncMock()
        return registry

    @pytest.fixture
    def loader(self, mock_registry, temp_dir):
        """Create a loader with mock registry and temp directory."""
        return PluginLoader(registry=mock_registry, plugin_dir=temp_dir)

    async def test_install_plugin_success(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test successful plugin installation."""
        mock_registry.get.return_value = sample_plugin_spec

        # Mock the import process
        with patch("importlib.import_module") as mock_import:
            mock_module = MagicMock()
            mock_class = MagicMock()
            mock_module.TestPlugin = mock_class
            mock_import.return_value = mock_module

            # Mock subprocess for pip install
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

                result = await loader.install("test-plugin", "1.0.0")

                assert result == mock_class
                assert loader.is_installed("test-plugin")
                mock_registry.get.assert_called_once_with("test-plugin", "1.0.0")

    async def test_install_plugin_already_installed(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test installing an already installed plugin without upgrade."""
        # Pre-install the plugin
        loader._specs["test-plugin"] = sample_plugin_spec
        loader._installed["test-plugin"] = MagicMock()

        result = await loader.install("test-plugin")

        # Should return cached version without calling registry
        assert result == loader._installed["test-plugin"]
        mock_registry.get.assert_not_called()

    async def test_install_plugin_upgrade(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test upgrading an installed plugin."""
        # Pre-install old version
        old_spec = sample_plugin_spec.model_copy()
        old_spec.version = "0.9.0"
        loader._specs["test-plugin"] = old_spec
        loader._installed["test-plugin"] = MagicMock()

        # New version
        mock_registry.get.return_value = sample_plugin_spec

        with patch("importlib.import_module") as mock_import:
            mock_module = MagicMock()
            mock_class = MagicMock()
            mock_module.TestPlugin = mock_class
            mock_import.return_value = mock_module

            with patch("subprocess.run"):
                result = await loader.install("test-plugin", upgrade=True)

                # Should call registry for upgrade
                mock_registry.get.assert_called_once()
                assert loader._specs["test-plugin"].version == "1.0.0"

    async def test_install_invalid_entry_point(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test installing plugin with invalid entry point format."""
        sample_plugin_spec.entry_point = "invalid_format"
        mock_registry.get.return_value = sample_plugin_spec

        with patch("subprocess.run"):
            with pytest.raises(PluginInstallError) as exc_info:
                await loader.install("test-plugin")

            assert "Invalid entry point format" in str(exc_info.value)

    async def test_install_import_error(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test installing plugin with import error."""
        mock_registry.get.return_value = sample_plugin_spec

        with patch("importlib.import_module") as mock_import:
            mock_import.side_effect = ImportError("Module not found")

            with patch("subprocess.run"):
                with pytest.raises(PluginLoadError) as exc_info:
                    await loader.install("test-plugin")

                assert "Failed to import" in str(exc_info.value)

    def test_get_installed_plugin(self, loader: PluginLoader):
        """Test getting an installed plugin."""
        mock_class = MagicMock()
        loader._installed["test-plugin"] = mock_class

        result = loader.get("test-plugin")
        assert result == mock_class

    def test_get_not_installed_plugin(self, loader: PluginLoader):
        """Test getting a plugin that's not installed."""
        with pytest.raises(PluginNotInstalledError) as exc_info:
            loader.get("nonexistent")

        assert exc_info.value.name == "nonexistent"

    def test_get_spec(
        self,
        loader: PluginLoader,
        sample_plugin_spec: PluginSpec,
    ):
        """Test getting plugin specification."""
        loader._specs["test-plugin"] = sample_plugin_spec

        spec = loader.get_spec("test-plugin")
        assert spec.name == "test-plugin"

    def test_list_installed(
        self,
        loader: PluginLoader,
        sample_plugin_spec: PluginSpec,
    ):
        """Test listing installed plugins."""
        loader._specs["plugin-1"] = sample_plugin_spec
        loader._specs["plugin-2"] = sample_plugin_spec.model_copy()
        loader._specs["plugin-2"].name = "plugin-2"

        plugins = loader.list_installed()
        assert len(plugins) == 2

    async def test_uninstall_plugin(
        self,
        loader: PluginLoader,
        sample_plugin_spec: PluginSpec,
    ):
        """Test uninstalling a plugin."""
        loader._specs["test-plugin"] = sample_plugin_spec
        loader._installed["test-plugin"] = MagicMock()

        result = await loader.uninstall("test-plugin")

        assert result is True
        assert "test-plugin" not in loader._specs
        assert "test-plugin" not in loader._installed

    async def test_uninstall_not_installed(self, loader: PluginLoader):
        """Test uninstalling a plugin that's not installed."""
        result = await loader.uninstall("nonexistent")
        assert result is False

    async def test_check_updates(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test checking for updates."""
        # Install old version
        old_spec = sample_plugin_spec.model_copy()
        old_spec.version = "0.9.0"
        loader._specs["test-plugin"] = old_spec

        # Registry returns new version
        mock_registry.get.return_value = sample_plugin_spec

        updates = await loader.check_updates()

        assert "test-plugin" in updates
        assert updates["test-plugin"] == "1.0.0"

    async def test_check_updates_no_updates(
        self,
        loader: PluginLoader,
        mock_registry: MagicMock,
        sample_plugin_spec: PluginSpec,
    ):
        """Test checking updates when all plugins are current."""
        loader._specs["test-plugin"] = sample_plugin_spec
        mock_registry.get.return_value = sample_plugin_spec

        updates = await loader.check_updates()
        assert len(updates) == 0

    def test_is_installed(
        self,
        loader: PluginLoader,
        sample_plugin_spec: PluginSpec,
    ):
        """Test checking if plugin is installed."""
        assert loader.is_installed("test-plugin") is False

        loader._specs["test-plugin"] = sample_plugin_spec
        assert loader.is_installed("test-plugin") is True

    def test_load_installed_from_manifest(self, temp_dir, mock_registry):
        """Test loading installed plugins from manifest."""
        # Create manifest
        manifest = {
            "test-plugin": {
                "name": "test-plugin",
                "version": "1.0.0",
                "description": "Test",
                "author": "Author",
                "license": "MIT",
                "repository": "https://github.com/test/test",
                "plugin_type": "tool",
                "autogen_version": ">=0.7.5",
                "python_version": ">=3.10",
                "entry_point": "test:Test",
            }
        }

        manifest_path = temp_dir / "manifest.json"
        with open(manifest_path, "w") as f:
            json.dump(manifest, f)

        # Create loader which should load from manifest
        loader = PluginLoader(registry=mock_registry, plugin_dir=temp_dir)

        assert "test-plugin" in loader._specs
        assert loader._specs["test-plugin"].version == "1.0.0"


class TestGetLoader:
    """Tests for get_loader function."""

    def test_get_loader_default(self):
        """Test getting loader with default settings."""
        loader = get_loader()
        assert isinstance(loader, PluginLoader)

    def test_get_loader_with_registry(self):
        """Test getting loader with custom registry."""
        registry = MagicMock(spec=PluginRegistry)
        loader = get_loader(registry=registry)
        assert loader._registry == registry
