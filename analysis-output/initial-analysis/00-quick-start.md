# AutoGen Analysis: Quick Start Guide

**Read this first** - A 5-minute overview of key findings.

**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## What is AutoGen?

AutoGen is Microsoft's framework for building **multi-agent AI applications**. Think of it as a sophisticated toolkit for creating AI agents that can:

- Collaborate with each other (multi-agent patterns)
- Use tools and execute code
- Maintain conversation context and memory
- Stream responses in real-time
- Scale from local development to distributed systems

## Architecture at a Glance

```
┌─────────────────────────────────────────┐
│  AutoGen Studio (No-code GUI)           │
├─────────────────────────────────────────┤
│  autogen-agentchat (High-level API)     │
│  - AssistantAgent, Teams, Handoffs      │
├─────────────────────────────────────────┤
│  autogen-ext (Extensions)               │
│  - OpenAI, Anthropic, Azure clients     │
│  - Code executors, Web surfer           │
├─────────────────────────────────────────┤
│  autogen-core (Foundation)              │
│  - Actor model, Message routing         │
│  - Subscriptions, Telemetry             │
└─────────────────────────────────────────┘
```

## Key Numbers

| Metric | Value |
|--------|-------|
| Python Source Lines | 52,289 |
| Test Files | 98 |
| Core Packages | 9 |
| LLM Provider Integrations | 7 |
| CI/CD Workflows | 12 |

## Core Concepts (5 things to know)

### 1. Agents are Actors
Agents in AutoGen follow the Actor model—they're isolated units that communicate through message passing. No shared state, easy to reason about.

```python
class MyAgent(RoutedAgent):
    @message_handler
    async def handle(self, message: MyMessage, ctx: MessageContext) -> Response:
        return Response(content="Hello!")
```

### 2. Three Ways to Route Messages
- **Direct send**: Point-to-point RPC
- **Publish/Subscribe**: Topic-based broadcasting
- **Handoffs**: Transfer control between agents

### 3. Layered Design for Different Needs
- **Quick prototype?** Use `autogen-agentchat` with `AssistantAgent`
- **Need control?** Drop to `autogen-core` with `RoutedAgent`
- **Enterprise scale?** Use gRPC distributed runtime

### 4. Everything is Configurable
All components serialize to YAML/JSON via Pydantic. You can version, share, and reproduce agent configurations.

### 5. Built for Observability
OpenTelemetry traces every message, structured event logging captures agent behavior.

## Where to Start Reading

1. **Blog 1**: Architecture overview - understand the WHY
2. **Blog 2**: AssistantAgent deep dive - the most-used component
3. **Blog 3**: Patterns and practices - how to build well
4. **RFCs**: See what could be improved

## Red Flags Found

- Subscription state not persisted (acknowledged in code)
- Some deprecated patterns still in use
- Windows test coverage limited
- Some heavyweight dependencies

## Green Flags Found

- Excellent type safety (Pyright + MyPy)
- Comprehensive test infrastructure
- Clean separation of concerns
- Active development (weekly releases)

## Quick Links

- [Repository Structure](./repository-structure.md)
- [Dependency Graph](./dependency-graph.md)
- [Metrics Summary](./metrics-summary.md)
- [Terminology Glossary](./terminology-glossary.md)

## File Locations for Key Components

| Component | Path |
|-----------|------|
| Agent Protocol | `python/packages/autogen-core/src/autogen_core/_agent.py` |
| Runtime | `python/packages/autogen-core/src/autogen_core/_single_threaded_agent_runtime.py` |
| AssistantAgent | `python/packages/autogen-agentchat/src/autogen_agentchat/agents/_assistant_agent.py` |
| OpenAI Client | `python/packages/autogen-ext/src/autogen_ext/models/openai/` |
| Team Orchestration | `python/packages/autogen-agentchat/src/autogen_agentchat/teams/` |
