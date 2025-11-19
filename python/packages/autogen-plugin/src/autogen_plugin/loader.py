"""Plugin loader for installing and loading plugins."""

from __future__ import annotations

import importlib
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

from .registry import PluginRegistry, get_registry
from .spec import PluginSpec

logger = logging.getLogger(__name__)


class PluginNotInstalledError(Exception):
    """Raised when trying to use a plugin that is not installed."""

    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Plugin '{name}' is not installed. Run 'autogen-plugin install {name}' first.")


class PluginInstallError(Exception):
    """Raised when plugin installation fails."""

    def __init__(self, name: str, reason: str):
        self.name = name
        self.reason = reason
        super().__init__(f"Failed to install plugin '{name}': {reason}")


class PluginLoadError(Exception):
    """Raised when plugin loading fails."""

    def __init__(self, name: str, reason: str):
        self.name = name
        self.reason = reason
        super().__init__(f"Failed to load plugin '{name}': {reason}")


class PluginLoader:
    """Load and instantiate plugins.

    This class manages the installation and loading of plugins from the
    AutoGen plugin registry.

    Example:
        ```python
        from autogen_plugin import PluginLoader, get_registry

        loader = PluginLoader(get_registry())

        # Install a plugin
        WebScraperTool = await loader.install("community-web-scraper")

        # Use the plugin
        tool = WebScraperTool(api_key="...")
        ```
    """

    def __init__(
        self,
        registry: PluginRegistry | None = None,
        plugin_dir: Path | None = None,
    ):
        """Initialize the plugin loader.

        Args:
            registry: Plugin registry to use. Defaults to the default registry.
            plugin_dir: Directory for storing plugin metadata. Defaults to
                ~/.autogen/plugins.
        """
        self._registry = registry or get_registry()
        self._plugin_dir = plugin_dir or Path.home() / ".autogen" / "plugins"
        self._plugin_dir.mkdir(parents=True, exist_ok=True)
        self._installed: dict[str, Any] = {}
        self._specs: dict[str, PluginSpec] = {}
        self._load_installed()

    def _load_installed(self) -> None:
        """Load information about installed plugins from disk."""
        manifest_path = self._plugin_dir / "manifest.json"
        if manifest_path.exists():
            try:
                with open(manifest_path) as f:
                    data = json.load(f)
                for name, spec_data in data.items():
                    self._specs[name] = PluginSpec.model_validate(spec_data)
            except Exception as e:
                logger.warning(f"Failed to load plugin manifest: {e}")

    def _save_installed(self) -> None:
        """Save information about installed plugins to disk."""
        manifest_path = self._plugin_dir / "manifest.json"
        data = {name: spec.model_dump() for name, spec in self._specs.items()}
        with open(manifest_path, "w") as f:
            json.dump(data, f, indent=2, default=str)

    async def install(
        self,
        name: str,
        version: str = "latest",
        upgrade: bool = False,
    ) -> type[Any]:
        """Install a plugin from the registry.

        Args:
            name: Plugin name.
            version: Plugin version (default: "latest").
            upgrade: Whether to upgrade if already installed.

        Returns:
            The plugin class.

        Raises:
            PluginInstallError: If installation fails.
            PluginLoadError: If loading fails after installation.
        """
        # Check if already installed
        if name in self._specs and not upgrade:
            logger.info(f"Plugin '{name}' is already installed. Use upgrade=True to reinstall.")
            return self.get(name)

        # Get plugin spec from registry
        try:
            spec = await self._registry.get(name, version)
        except Exception as e:
            raise PluginInstallError(name, str(e)) from e

        # Install dependencies
        if spec.dependencies:
            logger.info(f"Installing dependencies for '{name}': {spec.dependencies}")
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--quiet", *spec.dependencies],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if result.stdout:
                    logger.debug(result.stdout)
            except subprocess.CalledProcessError as e:
                raise PluginInstallError(name, f"Failed to install dependencies: {e.stderr}") from e

        # Import entry point
        try:
            module_name, class_name = spec.entry_point.split(":")
            module = importlib.import_module(module_name)
            plugin_class = getattr(module, class_name)
        except ValueError:
            raise PluginInstallError(
                name, f"Invalid entry point format: '{spec.entry_point}'. Expected 'module:ClassName'"
            )
        except ImportError as e:
            raise PluginLoadError(name, f"Failed to import module '{module_name}': {e}") from e
        except AttributeError:
            raise PluginLoadError(name, f"Class '{class_name}' not found in module '{module_name}'")

        # Store the installed plugin
        self._installed[name] = plugin_class
        self._specs[name] = spec
        self._save_installed()

        logger.info(f"Successfully installed plugin '{name}' version '{spec.version}'")
        return plugin_class

    def get(self, name: str) -> type[Any]:
        """Get an installed plugin class.

        Args:
            name: Plugin name.

        Returns:
            The plugin class.

        Raises:
            PluginNotInstalledError: If the plugin is not installed.
        """
        # Try to load from cache first
        if name in self._installed:
            return self._installed[name]

        # Check if we have the spec
        if name not in self._specs:
            raise PluginNotInstalledError(name)

        # Try to load it
        spec = self._specs[name]
        try:
            module_name, class_name = spec.entry_point.split(":")
            module = importlib.import_module(module_name)
            plugin_class = getattr(module, class_name)
            self._installed[name] = plugin_class
            return plugin_class
        except Exception as e:
            raise PluginLoadError(name, str(e)) from e

    def get_spec(self, name: str) -> PluginSpec:
        """Get the specification of an installed plugin.

        Args:
            name: Plugin name.

        Returns:
            Plugin specification.

        Raises:
            PluginNotInstalledError: If the plugin is not installed.
        """
        if name not in self._specs:
            raise PluginNotInstalledError(name)
        return self._specs[name]

    def list_installed(self) -> list[PluginSpec]:
        """List all installed plugins.

        Returns:
            List of installed plugin specifications.
        """
        return list(self._specs.values())

    async def uninstall(self, name: str) -> bool:
        """Uninstall a plugin.

        Note: This only removes the plugin from the manifest.
        Dependencies are not removed.

        Args:
            name: Plugin name.

        Returns:
            True if uninstalled, False if not found.
        """
        if name not in self._specs:
            return False

        del self._specs[name]
        if name in self._installed:
            del self._installed[name]
        self._save_installed()

        logger.info(f"Uninstalled plugin '{name}'")
        return True

    async def check_updates(self) -> dict[str, str]:
        """Check for updates to installed plugins.

        Returns:
            Dictionary mapping plugin names to their latest available versions.
        """
        updates: dict[str, str] = {}

        for name, spec in self._specs.items():
            try:
                latest_spec = await self._registry.get(name, "latest")
                if latest_spec.version != spec.version:
                    updates[name] = latest_spec.version
            except Exception as e:
                logger.warning(f"Failed to check updates for '{name}': {e}")

        return updates

    def is_installed(self, name: str) -> bool:
        """Check if a plugin is installed.

        Args:
            name: Plugin name.

        Returns:
            True if installed, False otherwise.
        """
        return name in self._specs


def get_loader(registry: PluginRegistry | None = None) -> PluginLoader:
    """Get a configured plugin loader instance.

    Args:
        registry: Optional registry to use.

    Returns:
        Configured PluginLoader instance.
    """
    return PluginLoader(registry=registry)
