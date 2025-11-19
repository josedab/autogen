"""Plugin registry for managing and discovering plugins."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .spec import PluginInfo, PluginSpec, PluginVersion

logger = logging.getLogger(__name__)

# Default registry URL - can be overridden via environment variable or configuration
DEFAULT_REGISTRY_URL = "https://registry.autogen.dev"


class PluginNotFoundError(Exception):
    """Raised when a plugin is not found in the registry."""

    def __init__(self, name: str, version: str | None = None):
        self.name = name
        self.version = version
        if version:
            message = f"Plugin '{name}' version '{version}' not found in registry"
        else:
            message = f"Plugin '{name}' not found in registry"
        super().__init__(message)


class RegistryError(Exception):
    """Raised when there's an error communicating with the registry."""

    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)


class AuthenticationError(Exception):
    """Raised when authentication fails."""

    pass


class PluginRegistry:
    """Central registry of available plugins.

    This class provides methods to search, retrieve, and publish plugins
    to the AutoGen plugin registry.

    Example:
        ```python
        from autogen_plugin import PluginRegistry

        registry = PluginRegistry()

        # Search for plugins
        results = await registry.search("web scraper", plugin_type="tool")
        for plugin in results:
            print(f"{plugin.name} - {plugin.description}")

        # Get a specific plugin
        spec = await registry.get("community-web-scraper", "1.0.0")
        ```
    """

    def __init__(self, registry_url: str = DEFAULT_REGISTRY_URL, timeout: float = 30.0):
        """Initialize the plugin registry client.

        Args:
            registry_url: Base URL of the plugin registry API.
            timeout: Request timeout in seconds.
        """
        self._url = registry_url.rstrip("/")
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout),
                follow_redirects=True,
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "PluginRegistry":
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit."""
        await self.close()

    async def search(
        self,
        query: str = "",
        plugin_type: str | None = None,
        tags: list[str] | None = None,
        author: str | None = None,
        sort_by: str = "relevance",
        page: int = 1,
        per_page: int = 20,
    ) -> list[PluginInfo]:
        """Search for plugins in the registry.

        Args:
            query: Search query string.
            plugin_type: Filter by plugin type (agent, tool, memory, model, integration).
            tags: Filter by tags.
            author: Filter by author.
            sort_by: Sort order (relevance, downloads, rating, updated).
            page: Page number for pagination.
            per_page: Number of results per page.

        Returns:
            List of matching plugins.

        Raises:
            RegistryError: If the registry request fails.
        """
        client = await self._get_client()

        params: dict[str, Any] = {
            "page": page,
            "per_page": per_page,
            "sort": sort_by,
        }

        if query:
            params["q"] = query
        if plugin_type:
            params["type"] = plugin_type
        if tags:
            params["tags"] = ",".join(tags)
        if author:
            params["author"] = author

        try:
            response = await client.get(f"{self._url}/api/v1/plugins/search", params=params)
            response.raise_for_status()
            data = response.json()

            return [PluginInfo.model_validate(p) for p in data.get("plugins", [])]

        except httpx.HTTPStatusError as e:
            logger.error(f"Registry search failed: {e.response.status_code}")
            raise RegistryError(f"Search failed: {e.response.text}", e.response.status_code) from e
        except httpx.RequestError as e:
            logger.error(f"Registry request failed: {e}")
            raise RegistryError(f"Request failed: {str(e)}") from e

    async def get(self, name: str, version: str = "latest") -> PluginSpec:
        """Get a plugin specification from the registry.

        Args:
            name: Plugin name.
            version: Plugin version (default: "latest").

        Returns:
            Plugin specification.

        Raises:
            PluginNotFoundError: If the plugin is not found.
            RegistryError: If the registry request fails.
        """
        client = await self._get_client()

        try:
            response = await client.get(f"{self._url}/api/v1/plugins/{name}/{version}")

            if response.status_code == 404:
                raise PluginNotFoundError(name, version)

            response.raise_for_status()
            return PluginSpec.model_validate(response.json())

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise PluginNotFoundError(name, version) from e
            logger.error(f"Registry get failed: {e.response.status_code}")
            raise RegistryError(f"Get failed: {e.response.text}", e.response.status_code) from e
        except httpx.RequestError as e:
            logger.error(f"Registry request failed: {e}")
            raise RegistryError(f"Request failed: {str(e)}") from e

    async def get_versions(self, name: str) -> list[PluginVersion]:
        """Get all versions of a plugin.

        Args:
            name: Plugin name.

        Returns:
            List of plugin versions.

        Raises:
            PluginNotFoundError: If the plugin is not found.
            RegistryError: If the registry request fails.
        """
        client = await self._get_client()

        try:
            response = await client.get(f"{self._url}/api/v1/plugins/{name}/versions")

            if response.status_code == 404:
                raise PluginNotFoundError(name)

            response.raise_for_status()
            data = response.json()

            return [PluginVersion.model_validate(v) for v in data.get("versions", [])]

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise PluginNotFoundError(name) from e
            logger.error(f"Registry get versions failed: {e.response.status_code}")
            raise RegistryError(f"Get versions failed: {e.response.text}", e.response.status_code) from e
        except httpx.RequestError as e:
            logger.error(f"Registry request failed: {e}")
            raise RegistryError(f"Request failed: {str(e)}") from e

    async def publish(self, spec: PluginSpec, token: str) -> dict[str, Any]:
        """Publish a plugin to the registry.

        Args:
            spec: Plugin specification.
            token: Authentication token.

        Returns:
            Response from the registry.

        Raises:
            AuthenticationError: If authentication fails.
            RegistryError: If the publish request fails.
        """
        client = await self._get_client()

        try:
            response = await client.post(
                f"{self._url}/api/v1/plugins",
                json=spec.model_dump(),
                headers={"Authorization": f"Bearer {token}"},
            )

            if response.status_code == 401:
                raise AuthenticationError("Invalid or expired token")

            if response.status_code == 403:
                raise AuthenticationError("Insufficient permissions to publish")

            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise AuthenticationError(f"Authentication failed: {e.response.text}") from e
            logger.error(f"Registry publish failed: {e.response.status_code}")
            raise RegistryError(f"Publish failed: {e.response.text}", e.response.status_code) from e
        except httpx.RequestError as e:
            logger.error(f"Registry request failed: {e}")
            raise RegistryError(f"Request failed: {str(e)}") from e

    async def yank(self, name: str, version: str, token: str, reason: str = "") -> dict[str, Any]:
        """Yank (unpublish) a specific version of a plugin.

        Args:
            name: Plugin name.
            version: Version to yank.
            token: Authentication token.
            reason: Reason for yanking.

        Returns:
            Response from the registry.

        Raises:
            AuthenticationError: If authentication fails.
            PluginNotFoundError: If the plugin/version is not found.
            RegistryError: If the yank request fails.
        """
        client = await self._get_client()

        try:
            response = await client.delete(
                f"{self._url}/api/v1/plugins/{name}/{version}",
                headers={"Authorization": f"Bearer {token}"},
                params={"reason": reason} if reason else None,
            )

            if response.status_code == 401:
                raise AuthenticationError("Invalid or expired token")

            if response.status_code == 403:
                raise AuthenticationError("Insufficient permissions to yank")

            if response.status_code == 404:
                raise PluginNotFoundError(name, version)

            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise AuthenticationError(f"Authentication failed: {e.response.text}") from e
            if e.response.status_code == 404:
                raise PluginNotFoundError(name, version) from e
            logger.error(f"Registry yank failed: {e.response.status_code}")
            raise RegistryError(f"Yank failed: {e.response.text}", e.response.status_code) from e
        except httpx.RequestError as e:
            logger.error(f"Registry request failed: {e}")
            raise RegistryError(f"Request failed: {str(e)}") from e


def get_registry(registry_url: str | None = None) -> PluginRegistry:
    """Get a configured plugin registry instance.

    Args:
        registry_url: Optional registry URL override.

    Returns:
        Configured PluginRegistry instance.
    """
    import os

    url = registry_url or os.environ.get("AUTOGEN_REGISTRY_URL", DEFAULT_REGISTRY_URL)
    return PluginRegistry(registry_url=url)
