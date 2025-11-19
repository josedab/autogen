"""Standard benchmarks for AutoGen performance testing.

This module provides a suite of standard benchmarks that measure
common AutoGen usage patterns.
"""

import asyncio
from typing import Any

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import MaxMessageTermination
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_core import (
    AgentId,
    MessageContext,
    RoutedAgent,
    SingleThreadedAgentRuntime,
    default_subscription,
    message_handler,
)
from autogen_core.models import ChatCompletionClient

from autogen_bench.benchmarks import BenchmarkSuite

__all__ = [
    "create_standard_suite",
    "get_standard_suite",
]


def create_standard_suite(
    model_client: ChatCompletionClient | None = None,
) -> BenchmarkSuite:
    """Create the standard benchmark suite.

    Args:
        model_client: Optional model client for LLM-based benchmarks.
            If not provided, LLM benchmarks will be skipped.

    Returns:
        BenchmarkSuite with standard benchmarks.
    """
    suite = BenchmarkSuite("standard")

    # Message for echo agents
    class EchoMessage:
        def __init__(self, content: str):
            self.content = content

    @default_subscription
    class EchoAgent(RoutedAgent):
        """Simple agent that echoes messages."""

        def __init__(self) -> None:
            super().__init__("EchoAgent")
            self.message_count = 0

        @message_handler
        async def handle_message(self, message: EchoMessage, ctx: MessageContext) -> EchoMessage:
            self.message_count += 1
            return EchoMessage(content=message.content)

    # Benchmark: Message throughput (no LLM)
    async def benchmark_message_throughput() -> None:
        """Raw message throughput without LLM calls."""
        runtime = SingleThreadedAgentRuntime()

        await EchoAgent.register(runtime, "echo_agent", lambda: EchoAgent())

        runtime.start()

        # Send 100 messages
        for i in range(100):
            await runtime.send_message(
                EchoMessage(content=f"Message {i}"),
                AgentId("echo_agent", "default"),
            )

        await runtime.stop_when_idle()

    suite.add(
        "message_throughput",
        benchmark_message_throughput,
        "Raw message throughput without LLM (100 messages)",
    )

    # Benchmark: Runtime startup and shutdown
    async def benchmark_runtime_lifecycle() -> None:
        """Measure runtime startup and shutdown time."""
        runtime = SingleThreadedAgentRuntime()
        await EchoAgent.register(runtime, "lifecycle_agent", lambda: EchoAgent())
        runtime.start()
        await runtime.stop_when_idle()

    suite.add(
        "runtime_lifecycle",
        benchmark_runtime_lifecycle,
        "Runtime startup and shutdown",
    )

    # Benchmark: Agent registration
    async def benchmark_agent_registration() -> None:
        """Measure agent registration time."""
        runtime = SingleThreadedAgentRuntime()

        for i in range(10):
            await EchoAgent.register(runtime, f"agent_{i}", lambda: EchoAgent())

    suite.add(
        "agent_registration",
        benchmark_agent_registration,
        "Register 10 agents",
    )

    # LLM-based benchmarks (only if model_client provided)
    if model_client is not None:

        # Simple calculator tool for tool-based benchmarks
        async def calculator(expression: str) -> str:
            """Calculate a mathematical expression.

            Args:
                expression: Mathematical expression to evaluate.

            Returns:
                Result of the calculation.
            """
            try:
                # Safe eval for simple math
                result = eval(expression, {"__builtins__": {}}, {})  # noqa: S307
                return str(result)
            except Exception as e:
                return f"Error: {e}"

        # Benchmark: Single agent simple task
        async def benchmark_single_agent_simple() -> None:
            """Simple single-turn agent response."""
            agent = AssistantAgent(
                name="test_agent",
                model_client=model_client,
                system_message="You are a helpful assistant. Be concise.",
            )
            await agent.run(task="What is 2+2? Reply with just the number.")

        suite.add(
            "single_agent_simple",
            benchmark_single_agent_simple,
            "Simple single-turn agent response",
        )

        # Benchmark: Single agent with tools
        async def benchmark_single_agent_tools() -> None:
            """Agent with tool calls."""
            agent = AssistantAgent(
                name="calculator_agent",
                model_client=model_client,
                tools=[calculator],
                system_message="You are a calculator assistant. Use the calculator tool to compute results.",
            )
            await agent.run(task="Calculate 42 * 17")

        suite.add(
            "single_agent_tools",
            benchmark_single_agent_tools,
            "Agent with tool calls",
        )

        # Benchmark: Team round robin
        async def benchmark_team_round_robin() -> None:
            """Three-agent round robin team."""
            agent1 = AssistantAgent(
                name="agent_1",
                model_client=model_client,
                system_message="You are participant 1. Keep responses brief.",
            )
            agent2 = AssistantAgent(
                name="agent_2",
                model_client=model_client,
                system_message="You are participant 2. Keep responses brief.",
            )
            agent3 = AssistantAgent(
                name="agent_3",
                model_client=model_client,
                system_message="You are participant 3. Keep responses brief.",
            )

            team = RoundRobinGroupChat(
                participants=[agent1, agent2, agent3],
                termination_condition=MaxMessageTermination(6),
            )
            await team.run(task="Count from 1 to 3, each agent says one number.")

        suite.add(
            "team_round_robin",
            benchmark_team_round_robin,
            "Three-agent round robin team (6 messages)",
        )

    return suite


# Global standard suite instance (lazy initialization)
_standard_suite: BenchmarkSuite | None = None


def get_standard_suite() -> BenchmarkSuite:
    """Get the global standard benchmark suite (non-LLM benchmarks only).

    Returns:
        BenchmarkSuite with non-LLM standard benchmarks.
    """
    global _standard_suite
    if _standard_suite is None:
        _standard_suite = create_standard_suite()
    return _standard_suite


async def run_standard_benchmarks(
    model_client: ChatCompletionClient | None = None,
    iterations: int = 10,
    warmup: int = 1,
) -> Any:
    """Run all standard benchmarks.

    Args:
        model_client: Optional model client for LLM benchmarks.
        iterations: Number of iterations per benchmark.
        warmup: Number of warmup iterations.

    Returns:
        BenchmarkReport with results.
    """
    suite = create_standard_suite(model_client)
    return await suite.run_all(iterations=iterations, warmup=warmup)
