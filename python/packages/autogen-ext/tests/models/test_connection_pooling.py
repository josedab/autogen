"""
Tests for connection pooling functionality in model clients.

This module tests the connection pooling configuration for OpenAI, Azure OpenAI,
and Anthropic clients as specified in RFC-0001.
"""

import asyncio
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from autogen_core import CancellationToken
from autogen_core.models import (
    ModelInfo,
    UserMessage,
)

from autogen_ext.models.openai import AzureOpenAIChatCompletionClient, OpenAIChatCompletionClient
from autogen_ext.models.openai._openai_client import (
    DEFAULT_CONNECTION_TIMEOUT,
    DEFAULT_KEEPALIVE_TIMEOUT,
    DEFAULT_MAX_CONNECTIONS,
    _create_http_client,
)


class TestOpenAIConnectionPooling:
    """Tests for OpenAI client connection pooling."""

    def test_create_http_client_default_values(self) -> None:
        """Test that default connection pooling values are used when not specified."""
        config: Dict[str, Any] = {}
        client = _create_http_client(config)

        assert client is not None
        assert isinstance(client, httpx.AsyncClient)

        # Check that limits were set correctly
        limits = client._limits
        assert limits.max_keepalive_connections == DEFAULT_MAX_CONNECTIONS
        assert limits.max_connections == DEFAULT_MAX_CONNECTIONS * 2
        assert limits.keepalive_expiry == DEFAULT_KEEPALIVE_TIMEOUT

        # Check timeout
        assert client.timeout.connect == DEFAULT_CONNECTION_TIMEOUT

    def test_create_http_client_custom_values(self) -> None:
        """Test that custom connection pooling values are used when specified."""
        config = {
            "max_connections": 20,
            "keepalive_timeout": 60.0,
            "connection_timeout": 10.0,
        }
        client = _create_http_client(config)

        assert client is not None
        assert isinstance(client, httpx.AsyncClient)

        # Check that limits were set correctly
        limits = client._limits
        assert limits.max_keepalive_connections == 20
        assert limits.max_connections == 40  # 20 * 2
        assert limits.keepalive_expiry == 60.0

        # Check timeout
        assert client.timeout.connect == 10.0

    @patch("autogen_ext.models.openai._openai_client.AsyncOpenAI")
    def test_openai_client_uses_custom_http_client(self, mock_openai: MagicMock) -> None:
        """Test that OpenAIChatCompletionClient uses a custom HTTP client with pooling."""
        mock_instance = MagicMock()
        mock_openai.return_value = mock_instance

        client = OpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
            max_connections=15,
            keepalive_timeout=45.0,
            connection_timeout=8.0,
        )

        # Verify that AsyncOpenAI was called with http_client
        call_kwargs = mock_openai.call_args.kwargs
        assert "http_client" in call_kwargs

        http_client = call_kwargs["http_client"]
        assert isinstance(http_client, httpx.AsyncClient)
        assert http_client._limits.max_keepalive_connections == 15
        assert http_client._limits.keepalive_expiry == 45.0
        assert http_client.timeout.connect == 8.0

    @patch("autogen_ext.models.openai._openai_client.AsyncAzureOpenAI")
    def test_azure_client_uses_custom_http_client(self, mock_azure: MagicMock) -> None:
        """Test that AzureOpenAIChatCompletionClient uses a custom HTTP client with pooling."""
        mock_instance = MagicMock()
        mock_azure.return_value = mock_instance

        client = AzureOpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
            azure_endpoint="https://test.openai.azure.com/",
            api_version="2024-06-01",
            max_connections=25,
            keepalive_timeout=50.0,
            connection_timeout=7.0,
        )

        # Verify that AsyncAzureOpenAI was called with http_client
        call_kwargs = mock_azure.call_args.kwargs
        assert "http_client" in call_kwargs

        http_client = call_kwargs["http_client"]
        assert isinstance(http_client, httpx.AsyncClient)
        assert http_client._limits.max_keepalive_connections == 25
        assert http_client._limits.keepalive_expiry == 50.0
        assert http_client.timeout.connect == 7.0

    @pytest.mark.asyncio
    @patch("autogen_ext.models.openai._openai_client.AsyncOpenAI")
    async def test_openai_client_context_manager(self, mock_openai: MagicMock) -> None:
        """Test that OpenAIChatCompletionClient works as an async context manager."""
        mock_instance = MagicMock()
        mock_instance.close = AsyncMock()
        mock_openai.return_value = mock_instance

        async with OpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
        ) as client:
            assert client is not None

        # Verify close was called
        mock_instance.close.assert_called_once()

    @pytest.mark.asyncio
    @patch("autogen_ext.models.openai._openai_client.AsyncAzureOpenAI")
    async def test_azure_client_context_manager(self, mock_azure: MagicMock) -> None:
        """Test that AzureOpenAIChatCompletionClient works as an async context manager."""
        mock_instance = MagicMock()
        mock_instance.close = AsyncMock()
        mock_azure.return_value = mock_instance

        async with AzureOpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
            azure_endpoint="https://test.openai.azure.com/",
            api_version="2024-06-01",
        ) as client:
            assert client is not None

        # Verify close was called
        mock_instance.close.assert_called_once()

    @pytest.mark.asyncio
    @patch("autogen_ext.models.openai._openai_client.AsyncOpenAI")
    async def test_openai_client_close(self, mock_openai: MagicMock) -> None:
        """Test that close() properly releases connection pool resources."""
        mock_instance = MagicMock()
        mock_instance.close = AsyncMock()
        mock_openai.return_value = mock_instance

        client = OpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
        )

        await client.close()
        mock_instance.close.assert_called_once()


class TestAnthropicConnectionPooling:
    """Tests for Anthropic client connection pooling."""

    @patch("autogen_ext.models.anthropic._anthropic_client.AsyncAnthropic")
    def test_anthropic_client_uses_custom_http_client(self, mock_anthropic: MagicMock) -> None:
        """Test that AnthropicChatCompletionClient uses a custom HTTP client with pooling."""
        from autogen_ext.models.anthropic import AnthropicChatCompletionClient

        mock_instance = MagicMock()
        mock_anthropic.return_value = mock_instance

        client = AnthropicChatCompletionClient(
            model="claude-3-sonnet-20240229",
            api_key="test-key",
            max_connections=15,
            keepalive_timeout=45.0,
            connection_timeout=8.0,
        )

        # Verify that AsyncAnthropic was called with http_client
        call_kwargs = mock_anthropic.call_args.kwargs
        assert "http_client" in call_kwargs

        http_client = call_kwargs["http_client"]
        assert isinstance(http_client, httpx.AsyncClient)
        assert http_client._limits.max_keepalive_connections == 15
        assert http_client._limits.keepalive_expiry == 45.0
        assert http_client.timeout.connect == 8.0

    @pytest.mark.asyncio
    @patch("autogen_ext.models.anthropic._anthropic_client.AsyncAnthropic")
    async def test_anthropic_client_context_manager(self, mock_anthropic: MagicMock) -> None:
        """Test that AnthropicChatCompletionClient works as an async context manager."""
        from autogen_ext.models.anthropic import AnthropicChatCompletionClient

        mock_instance = MagicMock()
        mock_instance.close = AsyncMock()
        mock_anthropic.return_value = mock_instance

        async with AnthropicChatCompletionClient(
            model="claude-3-sonnet-20240229",
            api_key="test-key",
        ) as client:
            assert client is not None

        # Verify close was called
        mock_instance.close.assert_called_once()

    @pytest.mark.asyncio
    @patch("autogen_ext.models.anthropic._anthropic_client.AsyncAnthropic")
    async def test_anthropic_client_close(self, mock_anthropic: MagicMock) -> None:
        """Test that close() properly releases connection pool resources."""
        from autogen_ext.models.anthropic import AnthropicChatCompletionClient

        mock_instance = MagicMock()
        mock_instance.close = AsyncMock()
        mock_anthropic.return_value = mock_instance

        client = AnthropicChatCompletionClient(
            model="claude-3-sonnet-20240229",
            api_key="test-key",
        )

        await client.close()
        mock_instance.close.assert_called_once()


class TestConnectionPoolingBackwardCompatibility:
    """Tests to ensure backward compatibility with existing code."""

    @patch("autogen_ext.models.openai._openai_client.AsyncOpenAI")
    def test_openai_client_without_pool_params(self, mock_openai: MagicMock) -> None:
        """Test that OpenAIChatCompletionClient works without explicit pool parameters."""
        mock_instance = MagicMock()
        mock_openai.return_value = mock_instance

        # Create client without any pool parameters - should use defaults
        client = OpenAIChatCompletionClient(
            model="gpt-4o",
            api_key="test-key",
        )

        # Verify that AsyncOpenAI was still called with http_client (with defaults)
        call_kwargs = mock_openai.call_args.kwargs
        assert "http_client" in call_kwargs

        http_client = call_kwargs["http_client"]
        assert isinstance(http_client, httpx.AsyncClient)
        # Should use default values
        assert http_client._limits.max_keepalive_connections == DEFAULT_MAX_CONNECTIONS
        assert http_client._limits.keepalive_expiry == DEFAULT_KEEPALIVE_TIMEOUT
        assert http_client.timeout.connect == DEFAULT_CONNECTION_TIMEOUT

    @patch("autogen_ext.models.anthropic._anthropic_client.AsyncAnthropic")
    def test_anthropic_client_without_pool_params(self, mock_anthropic: MagicMock) -> None:
        """Test that AnthropicChatCompletionClient works without explicit pool parameters."""
        from autogen_ext.models.anthropic import AnthropicChatCompletionClient
        from autogen_ext.models.anthropic._anthropic_client import (
            DEFAULT_CONNECTION_TIMEOUT as ANTHROPIC_DEFAULT_CONNECTION_TIMEOUT,
            DEFAULT_KEEPALIVE_TIMEOUT as ANTHROPIC_DEFAULT_KEEPALIVE_TIMEOUT,
            DEFAULT_MAX_CONNECTIONS as ANTHROPIC_DEFAULT_MAX_CONNECTIONS,
        )

        mock_instance = MagicMock()
        mock_anthropic.return_value = mock_instance

        # Create client without any pool parameters - should use defaults
        client = AnthropicChatCompletionClient(
            model="claude-3-sonnet-20240229",
            api_key="test-key",
        )

        # Verify that AsyncAnthropic was still called with http_client (with defaults)
        call_kwargs = mock_anthropic.call_args.kwargs
        assert "http_client" in call_kwargs

        http_client = call_kwargs["http_client"]
        assert isinstance(http_client, httpx.AsyncClient)
        # Should use default values
        assert http_client._limits.max_keepalive_connections == ANTHROPIC_DEFAULT_MAX_CONNECTIONS
        assert http_client._limits.keepalive_expiry == ANTHROPIC_DEFAULT_KEEPALIVE_TIMEOUT
        assert http_client.timeout.connect == ANTHROPIC_DEFAULT_CONNECTION_TIMEOUT


class TestConfigurationModels:
    """Tests for configuration model handling of connection pooling parameters."""

    def test_openai_config_serialization(self) -> None:
        """Test that connection pooling parameters are serialized correctly in config."""
        from autogen_ext.models.openai.config import OpenAIClientConfigurationConfigModel

        config = OpenAIClientConfigurationConfigModel(
            model="gpt-4o",
            max_connections=20,
            keepalive_timeout=60.0,
            connection_timeout=10.0,
        )

        assert config.max_connections == 20
        assert config.keepalive_timeout == 60.0
        assert config.connection_timeout == 10.0

        # Test serialization
        config_dict = config.model_dump()
        assert config_dict["max_connections"] == 20
        assert config_dict["keepalive_timeout"] == 60.0
        assert config_dict["connection_timeout"] == 10.0

    def test_azure_config_serialization(self) -> None:
        """Test that Azure config handles connection pooling parameters correctly."""
        from autogen_ext.models.openai.config import AzureOpenAIClientConfigurationConfigModel

        config = AzureOpenAIClientConfigurationConfigModel(
            model="gpt-4o",
            azure_endpoint="https://test.openai.azure.com/",
            api_version="2024-06-01",
            max_connections=25,
            keepalive_timeout=45.0,
            connection_timeout=8.0,
        )

        assert config.max_connections == 25
        assert config.keepalive_timeout == 45.0
        assert config.connection_timeout == 8.0

    def test_anthropic_config_serialization(self) -> None:
        """Test that Anthropic config handles connection pooling parameters correctly."""
        from autogen_ext.models.anthropic.config import AnthropicClientConfigurationConfigModel

        config = AnthropicClientConfigurationConfigModel(
            model="claude-3-sonnet-20240229",
            max_connections=15,
            keepalive_timeout=50.0,
            connection_timeout=7.0,
        )

        assert config.max_connections == 15
        assert config.keepalive_timeout == 50.0
        assert config.connection_timeout == 7.0

        # Test serialization
        config_dict = config.model_dump()
        assert config_dict["max_connections"] == 15
        assert config_dict["keepalive_timeout"] == 50.0
        assert config_dict["connection_timeout"] == 7.0
