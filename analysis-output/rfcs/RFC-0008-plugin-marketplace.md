# RFC-0008: Plugin Marketplace Architecture

**Status:** Draft
**Author:** Analysis Team
**Created:** November 19, 2025
**Commit Reference:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Summary

Design a plugin marketplace architecture that enables community contribution of agents, tools, and integrations. This grows the ecosystem and reduces the burden on the core team.

## Motivation

### Current State

AutoGen extensions are in `autogen-ext`, maintained by the core team. Community contributions require:
- Fork and PR
- Core team review
- Release coordination

### Problems

1. **Slow contribution**: Weeks from idea to available
2. **Core team bottleneck**: Review all contributions
3. **Discoverability**: Hard to find community solutions
4. **Quality variance**: No standardized quality signals

### Goals

- Enable community to publish directly
- Maintain quality standards
- Improve discoverability
- Reduce core team burden

## Detailed Design

### Plugin Specification

```python
# autogen_plugin/spec.py

class PluginSpec(BaseModel):
    """Plugin specification."""

    name: str
    version: str
    description: str
    author: str
    license: str
    repository: str

    # Plugin type
    plugin_type: Literal["agent", "tool", "memory", "model", "integration"]

    # Dependencies
    autogen_version: str
    python_version: str
    dependencies: list[str]

    # Entry points
    entry_point: str  # e.g., "my_package:MyAgent"

    # Metadata
    tags: list[str]
    documentation_url: str | None = None
```

### Plugin Registry

```python
# autogen_plugin/registry.py

class PluginRegistry:
    """Central registry of available plugins."""

    def __init__(self, registry_url: str):
        self._url = registry_url

    async def search(
        self,
        query: str = "",
        plugin_type: str | None = None,
        tags: list[str] | None = None
    ) -> list[PluginInfo]:
        """Search for plugins."""
        response = await self._client.get(
            f"{self._url}/search",
            params={
                "q": query,
                "type": plugin_type,
                "tags": tags
            }
        )
        return [PluginInfo(**p) for p in response.json()]

    async def get(self, name: str, version: str = "latest") -> PluginSpec:
        """Get plugin specification."""
        response = await self._client.get(
            f"{self._url}/plugins/{name}/{version}"
        )
        return PluginSpec(**response.json())

    async def publish(self, spec: PluginSpec, token: str) -> None:
        """Publish a plugin."""
        await self._client.post(
            f"{self._url}/plugins",
            json=spec.dict(),
            headers={"Authorization": f"Bearer {token}"}
        )
```

### Plugin Loader

```python
# autogen_plugin/loader.py

class PluginLoader:
    """Load and instantiate plugins."""

    def __init__(self, registry: PluginRegistry):
        self._registry = registry
        self._installed: dict[str, Any] = {}

    async def install(self, name: str, version: str = "latest"):
        """Install a plugin."""
        spec = await self._registry.get(name, version)

        # Install dependencies
        subprocess.run([
            sys.executable, "-m", "pip", "install",
            *spec.dependencies
        ], check=True)

        # Import entry point
        module_name, class_name = spec.entry_point.split(":")
        module = importlib.import_module(module_name)
        plugin_class = getattr(module, class_name)

        self._installed[name] = plugin_class
        return plugin_class

    def get(self, name: str):
        """Get installed plugin."""
        if name not in self._installed:
            raise PluginNotInstalledError(name)
        return self._installed[name]
```

### CLI Interface

```bash
# Install plugin
autogen plugin install my-awesome-agent

# Search plugins
autogen plugin search "web scraper" --type tool

# List installed
autogen plugin list

# Publish
autogen plugin publish ./my-plugin --token $AUTOGEN_TOKEN
```

```python
# autogen_plugin/cli.py

@click.group()
def plugin():
    """Manage AutoGen plugins."""
    pass

@plugin.command()
@click.argument("name")
@click.option("--version", default="latest")
def install(name: str, version: str):
    """Install a plugin."""
    loader = PluginLoader(get_registry())
    asyncio.run(loader.install(name, version))
    click.echo(f"Installed {name}@{version}")

@plugin.command()
@click.argument("query", required=False)
@click.option("--type", "plugin_type")
def search(query: str, plugin_type: str):
    """Search for plugins."""
    registry = get_registry()
    results = asyncio.run(registry.search(query, plugin_type))
    for plugin in results:
        click.echo(f"{plugin.name} ({plugin.version}) - {plugin.description}")
```

### Usage in Code

```python
from autogen_plugin import PluginLoader, get_registry

# Load plugin
loader = PluginLoader(get_registry())
WebScraperTool = await loader.install("community-web-scraper")

# Use it
tool = WebScraperTool(api_key="...")
agent = AssistantAgent(
    name="researcher",
    model_client=model_client,
    tools=[tool]
)
```

### Quality Gates

```python
class QualityChecker:
    """Check plugin quality before publishing."""

    async def check(self, spec: PluginSpec) -> QualityReport:
        checks = [
            self._check_metadata(spec),
            self._check_tests(spec),
            self._check_documentation(spec),
            self._check_security(spec),
            self._check_compatibility(spec)
        ]

        results = await asyncio.gather(*checks)
        return QualityReport(
            passed=all(r.passed for r in results),
            checks=results
        )

    async def _check_tests(self, spec):
        # Require test coverage > 60%
        pass

    async def _check_security(self, spec):
        # Scan for vulnerabilities
        pass
```

### Web Interface

```
┌─────────────────────────────────────────┐
│  AutoGen Plugin Marketplace             │
├─────────────────────────────────────────┤
│  Search: [web scraper____________] [Go] │
├─────────────────────────────────────────┤
│                                         │
│  ┌─────────────────────────────────┐    │
│  │ community-web-scraper           │    │
│  │ ★★★★☆ (42 reviews)              │    │
│  │ Web scraping tool with JS       │    │
│  │ support                         │    │
│  │ [Install] [View Docs]           │    │
│  └─────────────────────────────────┘    │
│                                         │
│  ┌─────────────────────────────────┐    │
│  │ enhanced-memory                 │    │
│  │ ★★★★★ (128 reviews)             │    │
│  │ Vector memory with compression  │    │
│  │ [Install] [View Docs]           │    │
│  └─────────────────────────────────┘    │
│                                         │
└─────────────────────────────────────────┘
```

## Implementation Plan

### Phase 1: Specification & Registry (10 days)
1. Define plugin spec
2. Build registry API
3. Database schema

### Phase 2: Loader & CLI (10 days)
1. Plugin loader
2. CLI commands
3. Dependency resolution

### Phase 3: Quality & Security (10 days)
1. Quality checks
2. Security scanning
3. Review workflow

### Phase 4: Web Interface (10 days)
1. Search interface
2. Plugin pages
3. User accounts

**Total Effort:** 40 dev-days

## Backwards Compatibility

- **Purely additive**: Existing code unchanged
- **Optional adoption**: Plugins opt-in
- **autogen-ext unchanged**: Core extensions stay in package

## Alternatives Considered

### 1. GitHub-Only

Use GitHub releases for distribution.

**Rejected because:**
- No central discovery
- No quality signals
- Hard to search

### 2. PyPI-Only

Publish all plugins to PyPI.

**Kept as backend:** Plugins published to PyPI, registry adds metadata.

## Open Questions

1. **Who moderates plugins?**
   - Community moderators?
   - Automated only?

2. **How to handle malicious plugins?**
   - Sandboxing?
   - Code review requirement?

3. **Monetization?**
   - Commercial plugins?
   - Sponsorship?

## Success Criteria

- [ ] 50+ community plugins in year 1
- [ ] < 24h publish time
- [ ] Quality score visible
- [ ] Security scanning automated
- [ ] Search returns relevant results

## References

- [npm registry](https://www.npmjs.com/)
- [VS Code marketplace](https://marketplace.visualstudio.com/)
- [Terraform registry](https://registry.terraform.io/)
