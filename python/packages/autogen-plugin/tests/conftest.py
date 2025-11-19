"""Pytest configuration and fixtures for autogen-plugin tests."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from autogen_plugin import PluginInfo, PluginSpec


@pytest.fixture
def sample_plugin_spec() -> PluginSpec:
    """Create a sample plugin specification for testing."""
    return PluginSpec(
        name="test-plugin",
        version="1.0.0",
        description="A test plugin for unit testing purposes",
        author="Test Author",
        license="MIT",
        repository="https://github.com/test/test-plugin",
        plugin_type="tool",
        autogen_version=">=0.7.5",
        python_version=">=3.10",
        dependencies=["requests>=2.25.0"],
        entry_point="test_plugin:TestPlugin",
        tags=["test", "example"],
        documentation_url="https://docs.test.com",
    )


@pytest.fixture
def sample_plugin_info() -> PluginInfo:
    """Create a sample plugin info for testing."""
    return PluginInfo(
        name="test-plugin",
        version="1.0.0",
        description="A test plugin",
        author="Test Author",
        plugin_type="tool",
        tags=["test"],
        downloads=100,
        rating=4.5,
        rating_count=10,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )


@pytest.fixture
def temp_plugin_dir(sample_plugin_spec: PluginSpec) -> Path:
    """Create a temporary plugin directory with basic structure."""
    with tempfile.TemporaryDirectory() as tmpdir:
        plugin_dir = Path(tmpdir)

        # Create plugin.json
        with open(plugin_dir / "plugin.json", "w") as f:
            json.dump(sample_plugin_spec.model_dump(), f, default=str)

        # Create README
        with open(plugin_dir / "README.md", "w") as f:
            f.write(
                "# Test Plugin\n\nA test plugin for unit testing.\n\n"
                "## Installation\n\n```\npip install test-plugin\n```\n"
            )

        # Create LICENSE
        with open(plugin_dir / "LICENSE", "w") as f:
            f.write("MIT License\n\nCopyright (c) 2025 Test Author\n")

        # Create src directory
        src_dir = plugin_dir / "src" / "test_plugin"
        src_dir.mkdir(parents=True)

        # Create __init__.py
        with open(src_dir / "__init__.py", "w") as f:
            f.write('"""Test plugin."""\n\nfrom .plugin import TestPlugin\n\n__all__ = ["TestPlugin"]\n')

        # Create plugin.py
        with open(src_dir / "plugin.py", "w") as f:
            f.write(
                '"""Test plugin implementation."""\n\n\nclass TestPlugin:\n'
                '    """A test plugin class."""\n\n'
                "    def __init__(self):\n"
                '        """Initialize the plugin."""\n'
                "        pass\n"
            )

        # Create tests directory
        tests_dir = plugin_dir / "tests"
        tests_dir.mkdir()

        with open(tests_dir / "test_plugin.py", "w") as f:
            f.write(
                "import pytest\n\n\ndef test_placeholder():\n"
                '    """Placeholder test."""\n'
                "    assert True\n"
            )

        yield plugin_dir


@pytest.fixture
def mock_registry_response() -> dict[str, Any]:
    """Create a mock registry API response."""
    return {
        "plugins": [
            {
                "name": "plugin-1",
                "version": "1.0.0",
                "description": "First test plugin",
                "author": "Author 1",
                "plugin_type": "tool",
                "tags": ["web", "scraper"],
                "downloads": 1000,
                "rating": 4.5,
                "rating_count": 20,
            },
            {
                "name": "plugin-2",
                "version": "2.1.0",
                "description": "Second test plugin",
                "author": "Author 2",
                "plugin_type": "agent",
                "tags": ["ai", "assistant"],
                "downloads": 500,
                "rating": 4.0,
                "rating_count": 10,
            },
        ]
    }
