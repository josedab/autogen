"""Tests for plugin registry."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from autogen_plugin import (
    PluginNotFoundError,
    PluginRegistry,
    PluginSpec,
    RegistryError,
    get_registry,
)


class TestPluginRegistry:
    """Tests for PluginRegistry class."""

    @pytest.fixture
    def registry(self):
        """Create a test registry instance."""
        return PluginRegistry(registry_url="https://test-registry.example.com")

    async def test_search_success(
        self,
        registry: PluginRegistry,
        mock_registry_response: dict[str, Any],
    ):
        """Test successful plugin search."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.json.return_value = mock_registry_response
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.get.return_value = mock_response
            mock_client.return_value = client

            results = await registry.search("test")

            assert len(results) == 2
            assert results[0].name == "plugin-1"
            assert results[1].name == "plugin-2"
            client.get.assert_called_once()

    async def test_search_with_filters(self, registry: PluginRegistry):
        """Test search with filters."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.json.return_value = {"plugins": []}
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.get.return_value = mock_response
            mock_client.return_value = client

            await registry.search(
                query="web",
                plugin_type="tool",
                tags=["scraper"],
                author="test",
                sort_by="downloads",
            )

            # Verify params were passed
            call_kwargs = client.get.call_args
            params = call_kwargs.kwargs["params"]
            assert params["q"] == "web"
            assert params["type"] == "tool"
            assert params["tags"] == "scraper"

    async def test_search_empty_results(self, registry: PluginRegistry):
        """Test search with no results."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.json.return_value = {"plugins": []}
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.get.return_value = mock_response
            mock_client.return_value = client

            results = await registry.search("nonexistent")
            assert len(results) == 0

    async def test_search_request_error(self, registry: PluginRegistry):
        """Test search with request error."""
        with patch.object(registry, "_get_client") as mock_client:
            client = AsyncMock()
            client.get.side_effect = httpx.RequestError("Connection failed")
            mock_client.return_value = client

            with pytest.raises(RegistryError) as exc_info:
                await registry.search("test")

            assert "Connection failed" in str(exc_info.value)

    async def test_get_plugin_success(
        self,
        registry: PluginRegistry,
        sample_plugin_spec: PluginSpec,
    ):
        """Test getting a specific plugin."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.status_code = 200
            mock_response.json.return_value = sample_plugin_spec.model_dump()
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.get.return_value = mock_response
            mock_client.return_value = client

            spec = await registry.get("test-plugin", "1.0.0")

            assert spec.name == "test-plugin"
            assert spec.version == "1.0.0"

    async def test_get_plugin_not_found(self, registry: PluginRegistry):
        """Test getting a plugin that doesn't exist."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.status_code = 404

            client = AsyncMock()
            client.get.return_value = mock_response
            mock_client.return_value = client

            with pytest.raises(PluginNotFoundError) as exc_info:
                await registry.get("nonexistent", "1.0.0")

            assert exc_info.value.name == "nonexistent"

    async def test_publish_plugin_success(
        self,
        registry: PluginRegistry,
        sample_plugin_spec: PluginSpec,
    ):
        """Test publishing a plugin."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.status_code = 201
            mock_response.json.return_value = {"id": "123", "status": "published"}
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.post.return_value = mock_response
            mock_client.return_value = client

            result = await registry.publish(sample_plugin_spec, "test-token")

            assert result["status"] == "published"
            client.post.assert_called_once()

            # Verify authorization header
            call_kwargs = client.post.call_args
            headers = call_kwargs.kwargs["headers"]
            assert headers["Authorization"] == "Bearer test-token"

    async def test_publish_unauthorized(
        self,
        registry: PluginRegistry,
        sample_plugin_spec: PluginSpec,
    ):
        """Test publishing with invalid token."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.status_code = 401

            client = AsyncMock()
            client.post.return_value = mock_response
            mock_client.return_value = client

            from autogen_plugin import AuthenticationError

            with pytest.raises(AuthenticationError):
                await registry.publish(sample_plugin_spec, "invalid-token")

    async def test_yank_plugin_success(self, registry: PluginRegistry):
        """Test yanking a plugin version."""
        with patch.object(registry, "_get_client") as mock_client:
            mock_response = AsyncMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"status": "yanked"}
            mock_response.raise_for_status = AsyncMock()

            client = AsyncMock()
            client.delete.return_value = mock_response
            mock_client.return_value = client

            result = await registry.yank(
                "test-plugin", "1.0.0", "test-token", "Security issue"
            )

            assert result["status"] == "yanked"

    async def test_context_manager(self):
        """Test using registry as async context manager."""
        async with PluginRegistry() as registry:
            assert registry._client is None  # Client is lazy-loaded

    async def test_close(self, registry: PluginRegistry):
        """Test closing the registry."""
        # First create a client
        registry._client = AsyncMock()
        registry._client.aclose = AsyncMock()

        await registry.close()

        registry._client.aclose.assert_called_once()
        assert registry._client is None


class TestGetRegistry:
    """Tests for get_registry function."""

    def test_get_registry_default(self):
        """Test getting registry with default URL."""
        registry = get_registry()
        assert "autogen" in registry._url.lower() or "localhost" in registry._url.lower()

    def test_get_registry_custom_url(self):
        """Test getting registry with custom URL."""
        registry = get_registry("https://custom.example.com")
        assert registry._url == "https://custom.example.com"

    def test_get_registry_from_env(self, monkeypatch):
        """Test getting registry URL from environment."""
        monkeypatch.setenv("AUTOGEN_REGISTRY_URL", "https://env.example.com")
        registry = get_registry()
        assert registry._url == "https://env.example.com"
