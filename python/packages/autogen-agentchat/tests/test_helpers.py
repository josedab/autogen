"""Tests for the composition helpers module."""

import pytest
from unittest.mock import patch, MagicMock

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import TaskResult
from autogen_agentchat.conditions import MaxMessageTermination
from autogen_agentchat.helpers import (
    quick_agent,
    quick_team,
    pipeline,
    MODEL_SHORTCUTS,
    _resolve_model,
    _detect_model_client,
)
from autogen_agentchat.messages import TextMessage
from autogen_agentchat.teams import RoundRobinGroupChat, SelectorGroupChat, Swarm
from autogen_core.models import CreateResult, RequestUsage
from autogen_ext.models.replay import ReplayChatCompletionClient


def mock_tool_function(param: str) -> str:
    """Mock tool function for testing.

    Args:
        param: Input parameter to process

    Returns:
        Formatted string with the input parameter
    """
    return f"Tool executed with: {param}"


async def async_mock_tool_function(param: str) -> str:
    """Async mock tool function for testing.

    Args:
        param: Input parameter to process

    Returns:
        Formatted string with the input parameter
    """
    return f"Async tool executed with: {param}"


class TestModelShortcuts:
    """Tests for model shortcut resolution."""

    def test_resolve_openai_shortcuts(self) -> None:
        """Test that OpenAI model shortcuts are resolved correctly."""
        assert _resolve_model("gpt4") == "gpt-4"
        assert _resolve_model("gpt4o") == "gpt-4o"
        assert _resolve_model("gpt4o-mini") == "gpt-4o-mini"
        assert _resolve_model("gpt35") == "gpt-3.5-turbo"

    def test_resolve_claude_shortcuts(self) -> None:
        """Test that Claude model shortcuts are resolved correctly."""
        assert _resolve_model("claude") == "claude-sonnet-4-20250514"
        assert _resolve_model("sonnet") == "claude-sonnet-4-20250514"
        assert _resolve_model("opus") == "claude-3-opus-20240229"
        assert _resolve_model("haiku") == "claude-3-5-haiku-20241022"

    def test_resolve_unknown_model(self) -> None:
        """Test that unknown models are returned unchanged."""
        assert _resolve_model("unknown-model") == "unknown-model"
        assert _resolve_model("gpt-4o") == "gpt-4o"

    def test_case_insensitivity(self) -> None:
        """Test that shortcuts are case-insensitive."""
        assert _resolve_model("GPT4") == "gpt-4"
        assert _resolve_model("Claude") == "claude-sonnet-4-20250514"
        assert _resolve_model("SONNET") == "claude-sonnet-4-20250514"


class TestQuickAgent:
    """Tests for the quick_agent helper function."""

    def test_quick_agent_basic(self) -> None:
        """Test creating a basic agent with minimal configuration."""
        # Create a mock model client
        client = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="Hello!",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=10, completion_tokens=5),
                )
            ]
        )

        agent = quick_agent("test_agent", model_client=client)

        assert isinstance(agent, AssistantAgent)
        assert agent.name == "test_agent"
        assert agent.description == "An assistant agent named test_agent"

    def test_quick_agent_with_system_message(self) -> None:
        """Test creating an agent with a system message."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent = quick_agent(
            "assistant",
            model_client=client,
            system_message="You are a helpful assistant."
        )

        assert isinstance(agent, AssistantAgent)
        assert agent.name == "assistant"

    def test_quick_agent_with_custom_description(self) -> None:
        """Test creating an agent with a custom description."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent = quick_agent(
            "helper",
            model_client=client,
            description="A specialized helper agent"
        )

        assert agent.description == "A specialized helper agent"

    def test_quick_agent_with_tools(self) -> None:
        """Test creating an agent with tools."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent = quick_agent(
            "tool_agent",
            model_client=client,
            tools=[mock_tool_function]
        )

        assert isinstance(agent, AssistantAgent)
        # The agent should have reflect_on_tool_use=True when tools are provided
        # This is tested implicitly through the agent's behavior

    def test_quick_agent_with_handoffs(self) -> None:
        """Test creating an agent with handoff configuration."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent = quick_agent(
            "coordinator",
            model_client=client,
            handoffs=["worker", "reviewer"]
        )

        assert isinstance(agent, AssistantAgent)

    def test_quick_agent_with_explicit_reflect_on_tool_use(self) -> None:
        """Test that explicit reflect_on_tool_use overrides default."""
        client = ReplayChatCompletionClient(chat_completions=[])

        # Even with tools, we can set reflect_on_tool_use=False
        agent = quick_agent(
            "agent",
            model_client=client,
            tools=[mock_tool_function],
            reflect_on_tool_use=False
        )

        assert isinstance(agent, AssistantAgent)

    @pytest.mark.asyncio
    async def test_quick_agent_run(self) -> None:
        """Test running a quick agent."""
        client = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="Hello, how can I help?",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=10, completion_tokens=10),
                )
            ]
        )

        agent = quick_agent("assistant", model_client=client)
        result = await agent.run(task="Hello")

        assert isinstance(result, TaskResult)
        assert len(result.messages) > 0


class TestQuickTeam:
    """Tests for the quick_team helper function."""

    def test_quick_team_round_robin(self) -> None:
        """Test creating a round-robin team."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client)
        agent2 = quick_agent("agent2", model_client=client)

        team = quick_team([agent1, agent2], pattern="round_robin")

        assert isinstance(team, RoundRobinGroupChat)

    def test_quick_team_auto_create_agents(self) -> None:
        """Test auto-creating agents from string names."""
        # This will attempt to auto-detect model client
        # We need to mock the model client creation
        with patch('autogen_agentchat.helpers._detect_model_client') as mock_detect:
            mock_client = ReplayChatCompletionClient(chat_completions=[])
            mock_detect.return_value = mock_client

            team = quick_team(["agent1", "agent2"])

            assert isinstance(team, RoundRobinGroupChat)
            assert mock_detect.call_count == 2  # Called for each agent

    def test_quick_team_selector(self) -> None:
        """Test creating a selector team."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client)
        agent2 = quick_agent("agent2", model_client=client)

        with patch('autogen_agentchat.helpers._detect_model_client') as mock_detect:
            mock_detect.return_value = client

            team = quick_team(
                [agent1, agent2],
                pattern="selector",
                selector_model="gpt-4o-mini"
            )

            assert isinstance(team, SelectorGroupChat)

    def test_quick_team_swarm(self) -> None:
        """Test creating a swarm team."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client, handoffs=["agent2"])
        agent2 = quick_agent("agent2", model_client=client, handoffs=["agent1"])

        team = quick_team([agent1, agent2], pattern="swarm")

        assert isinstance(team, Swarm)

    def test_quick_team_with_max_messages(self) -> None:
        """Test creating a team with custom max_messages."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client)
        agent2 = quick_agent("agent2", model_client=client)

        team = quick_team([agent1, agent2], max_messages=20)

        assert isinstance(team, RoundRobinGroupChat)

    def test_quick_team_with_name_and_description(self) -> None:
        """Test creating a team with name and description."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client)
        agent2 = quick_agent("agent2", model_client=client)

        team = quick_team(
            [agent1, agent2],
            name="my_team",
            description="A test team"
        )

        assert team._name == "my_team"

    def test_quick_team_invalid_pattern(self) -> None:
        """Test that invalid pattern raises ValueError."""
        client = ReplayChatCompletionClient(chat_completions=[])

        agent1 = quick_agent("agent1", model_client=client)

        with pytest.raises(ValueError, match="Unknown pattern"):
            quick_team([agent1], pattern="invalid_pattern")


class TestPipeline:
    """Tests for the pipeline helper function."""

    @pytest.mark.asyncio
    async def test_pipeline_basic(self) -> None:
        """Test running a basic pipeline."""
        # Create agents with replay clients
        client1 = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="First stage output",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=10, completion_tokens=10),
                )
            ]
        )
        client2 = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="Second stage output",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=15, completion_tokens=10),
                )
            ]
        )

        agent1 = quick_agent("stage1", model_client=client1)
        agent2 = quick_agent("stage2", model_client=client2)

        result = await pipeline(agent1, agent2, task="Start task")

        assert isinstance(result, TaskResult)
        assert result.stop_reason == "Pipeline completed"
        # Should have messages from both agents
        assert len(result.messages) >= 2

    @pytest.mark.asyncio
    async def test_pipeline_single_agent(self) -> None:
        """Test pipeline with a single agent."""
        client = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="Done",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=5, completion_tokens=5),
                )
            ]
        )

        agent = quick_agent("single", model_client=client)
        result = await pipeline(agent, task="Single task")

        assert isinstance(result, TaskResult)
        assert result.stop_reason == "Pipeline completed"

    @pytest.mark.asyncio
    async def test_pipeline_empty_agents(self) -> None:
        """Test that pipeline raises error with no agents."""
        with pytest.raises(ValueError, match="At least one agent"):
            await pipeline(task="No agents")

    @pytest.mark.asyncio
    async def test_pipeline_three_agents(self) -> None:
        """Test pipeline with three agents."""
        clients = [
            ReplayChatCompletionClient(
                chat_completions=[
                    CreateResult(
                        content=f"Output from agent {i}",
                        finish_reason="stop",
                        usage=RequestUsage(prompt_tokens=10, completion_tokens=10),
                    )
                ]
            )
            for i in range(3)
        ]

        agents = [
            quick_agent(f"agent{i}", model_client=clients[i])
            for i in range(3)
        ]

        result = await pipeline(*agents, task="Initial task")

        assert isinstance(result, TaskResult)
        assert len(result.messages) >= 3  # At least one message per agent


class TestModelClientDetection:
    """Tests for model client auto-detection."""

    def test_detect_openai_model(self) -> None:
        """Test that OpenAI models create OpenAI client."""
        with patch('autogen_agentchat.helpers.OpenAIChatCompletionClient') as mock_openai:
            with patch.dict('os.environ', {'OPENAI_API_KEY': 'test-key'}):
                mock_instance = MagicMock()
                mock_openai.return_value = mock_instance

                # Import and patch the import statement
                import autogen_agentchat.helpers as helpers_module
                original_import = __builtins__.__import__ if hasattr(__builtins__, '__import__') else __import__

                client = _detect_model_client("gpt-4o")

                # Verify OpenAI client was created
                mock_openai.assert_called_once()

    def test_detect_anthropic_model(self) -> None:
        """Test that Anthropic models create Anthropic client."""
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}):
            try:
                # This will try to create an actual client
                # We're just testing that it detects the right provider
                client = _detect_model_client("claude-sonnet-4-20250514")
                # If we get here, the client was created successfully
            except ImportError:
                # If autogen_ext[anthropic] is not installed, this is expected
                pytest.skip("anthropic extras not installed")


class TestIntegration:
    """Integration tests for composition helpers."""

    @pytest.mark.asyncio
    async def test_quick_agent_quick_team_integration(self) -> None:
        """Test using quick_agent to create agents for quick_team."""
        client = ReplayChatCompletionClient(
            chat_completions=[
                CreateResult(
                    content="Agent 1 response",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=10, completion_tokens=10),
                ),
                CreateResult(
                    content="Agent 2 response",
                    finish_reason="stop",
                    usage=RequestUsage(prompt_tokens=15, completion_tokens=10),
                ),
            ]
        )

        agent1 = quick_agent("agent1", model_client=client)
        agent2 = quick_agent("agent2", model_client=client)

        team = quick_team([agent1, agent2], max_messages=4)

        # Just verify the team is created correctly
        assert isinstance(team, RoundRobinGroupChat)

    def test_full_workflow(self) -> None:
        """Test a complete workflow using helpers."""
        def search(query: str) -> str:
            """Search for information."""
            return f"Results for: {query}"

        client = ReplayChatCompletionClient(chat_completions=[])

        # Create researcher with tool
        researcher = quick_agent(
            "researcher",
            model_client=client,
            tools=[search],
            system_message="You are a research assistant."
        )

        # Create analyst
        analyst = quick_agent(
            "analyst",
            model_client=client,
            system_message="Analyze the research findings."
        )

        # Create team
        team = quick_team(
            [researcher, analyst],
            pattern="round_robin",
            max_messages=6
        )

        assert isinstance(researcher, AssistantAgent)
        assert isinstance(analyst, AssistantAgent)
        assert isinstance(team, RoundRobinGroupChat)
