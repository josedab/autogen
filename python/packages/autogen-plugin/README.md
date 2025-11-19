# AutoGen Plugin Marketplace

A plugin marketplace architecture for AutoGen that enables community contribution of agents, tools, and integrations.

## Overview

The AutoGen Plugin Marketplace provides:

- **Plugin Discovery**: Search and browse community plugins
- **Easy Installation**: Install plugins with a single command
- **Quality Assurance**: Automated quality checks before publishing
- **Version Management**: Semantic versioning with upgrade support

## Installation

```bash
pip install autogen-plugin
```

## Quick Start

### Search for Plugins

```bash
# Search by query
autogen-plugin search "web scraper"

# Filter by type
autogen-plugin search --type tool

# Filter by tags
autogen-plugin search --tags "ai,nlp"
```

### Install a Plugin

```bash
# Install latest version
autogen-plugin install community-web-scraper

# Install specific version
autogen-plugin install community-web-scraper --version 1.2.0

# Upgrade existing plugin
autogen-plugin install community-web-scraper --upgrade
```

### Use Plugins in Code

```python
from autogen_plugin import PluginLoader, get_registry

async def main():
    # Get the registry and loader
    registry = get_registry()
    loader = PluginLoader(registry)

    # Install a plugin
    WebScraperTool = await loader.install("community-web-scraper")

    # Use the plugin
    tool = WebScraperTool(api_key="...")

    # Use with AutoGen agent
    from autogen_agentchat.agents import AssistantAgent

    agent = AssistantAgent(
        name="researcher",
        model_client=model_client,
        tools=[tool]
    )
```

### List Installed Plugins

```bash
autogen-plugin list
```

### Check for Updates

```bash
autogen-plugin check-updates
```

## Creating Plugins

### Initialize a New Plugin

```bash
autogen-plugin init ./my-plugin --name my-awesome-plugin --type tool
```

This creates a plugin structure:

```
my-plugin/
├── plugin.json           # Plugin specification
├── src/
│   └── my_awesome_plugin/
│       ├── __init__.py
│       └── plugin.py     # Main plugin implementation
└── tests/
    └── test_plugin.py
```

### Plugin Specification

The `plugin.json` file defines your plugin:

```json
{
  "name": "my-awesome-plugin",
  "version": "1.0.0",
  "description": "An awesome AutoGen plugin",
  "author": "Your Name",
  "license": "MIT",
  "repository": "https://github.com/you/my-awesome-plugin",
  "plugin_type": "tool",
  "autogen_version": ">=0.7.5",
  "python_version": ">=3.10",
  "dependencies": ["requests>=2.25.0"],
  "entry_point": "my_awesome_plugin:MyPlugin",
  "tags": ["web", "scraper"],
  "documentation_url": "https://docs.example.com"
}
```

### Plugin Types

- `agent`: Custom agent implementations
- `tool`: Tools for agents to use
- `memory`: Memory/storage implementations
- `model`: Model client implementations
- `integration`: Third-party service integrations

### Publishing

```bash
# Run quality checks
autogen-plugin publish ./my-plugin --check-only

# Publish to registry
autogen-plugin publish ./my-plugin --token $AUTOGEN_TOKEN
```

## Quality Requirements

Before publishing, plugins must pass quality checks:

1. **Metadata**: Complete and valid plugin.json
2. **Entry Point**: Valid and importable
3. **Tests**: Test coverage >= 60%
4. **Documentation**: README and docstrings
5. **License**: LICENSE file present
6. **Security**: No hardcoded secrets or vulnerable dependencies
7. **Compatibility**: Compatible with declared AutoGen/Python versions

## API Reference

### PluginRegistry

```python
from autogen_plugin import PluginRegistry

async with PluginRegistry() as registry:
    # Search for plugins
    plugins = await registry.search(
        query="scraper",
        plugin_type="tool",
        tags=["web"],
        sort_by="downloads"
    )

    # Get specific plugin
    spec = await registry.get("plugin-name", "1.0.0")

    # Get all versions
    versions = await registry.get_versions("plugin-name")
```

### PluginLoader

```python
from autogen_plugin import PluginLoader, get_registry

loader = PluginLoader(get_registry())

# Install plugin
PluginClass = await loader.install("plugin-name", version="1.0.0")

# Check if installed
if loader.is_installed("plugin-name"):
    PluginClass = loader.get("plugin-name")

# List installed
for spec in loader.list_installed():
    print(f"{spec.name} v{spec.version}")

# Check for updates
updates = await loader.check_updates()

# Uninstall
await loader.uninstall("plugin-name")
```

### QualityChecker

```python
from autogen_plugin import QualityChecker, PluginSpec
from pathlib import Path

checker = QualityChecker(min_test_coverage=60.0)

spec = PluginSpec(...)
report = await checker.check(spec, Path("./my-plugin"))

if report.passed:
    print(f"Quality score: {report.overall_score}/100")
else:
    for check in report.failed_checks:
        print(f"Failed: {check.name} - {check.message}")
```

## Configuration

### Environment Variables

- `AUTOGEN_REGISTRY_URL`: Custom registry URL (default: https://registry.autogen.dev)
- `AUTOGEN_TOKEN`: Authentication token for publishing

### Plugin Storage

Installed plugins are tracked in `~/.autogen/plugins/manifest.json`.

## Contributing

We welcome community contributions! Please see our [Contributing Guide](../../CONTRIBUTING.md) for details.

### Development Setup

```bash
# Clone the repository
git clone https://github.com/microsoft/autogen
cd autogen/python/packages/autogen-plugin

# Install development dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run type checking
mypy src tests
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE-CODE) file for details.
