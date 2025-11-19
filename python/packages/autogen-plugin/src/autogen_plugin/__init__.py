"""
AutoGen Plugin Marketplace - Community plugin management for AutoGen.

This package provides tools for discovering, installing, and publishing
plugins to the AutoGen ecosystem.

Example:
    ```python
    from autogen_plugin import PluginRegistry, PluginLoader

    # Search for plugins
    async with PluginRegistry() as registry:
        plugins = await registry.search("web scraper", plugin_type="tool")
        for plugin in plugins:
            print(f"{plugin.name} - {plugin.description}")

    # Install and use a plugin
    loader = PluginLoader(get_registry())
    WebScraperTool = await loader.install("community-web-scraper")
    tool = WebScraperTool(api_key="...")
    ```
"""

__version__ = "0.7.5"

from .loader import (
    PluginInstallError,
    PluginLoader,
    PluginLoadError,
    PluginNotInstalledError,
    get_loader,
)
from .quality import QualityChecker
from .registry import (
    AuthenticationError,
    PluginNotFoundError,
    PluginRegistry,
    RegistryError,
    get_registry,
)
from .spec import (
    PluginAuthor,
    PluginInfo,
    PluginSpec,
    PluginVersion,
    QualityCheck,
    QualityReport,
)

__all__ = [
    # Version
    "__version__",
    # Spec models
    "PluginSpec",
    "PluginInfo",
    "PluginVersion",
    "PluginAuthor",
    "QualityCheck",
    "QualityReport",
    # Registry
    "PluginRegistry",
    "get_registry",
    "PluginNotFoundError",
    "RegistryError",
    "AuthenticationError",
    # Loader
    "PluginLoader",
    "get_loader",
    "PluginNotInstalledError",
    "PluginInstallError",
    "PluginLoadError",
    # Quality
    "QualityChecker",
]
