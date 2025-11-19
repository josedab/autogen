# AutoGen Repository Structure

**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## High-Level Overview

```
autogen/
├── python/                      # Python implementation (primary)
│   ├── packages/                # 9 Python packages
│   ├── docs/                    # Sphinx documentation
│   ├── samples/                 # Example applications
│   └── templates/               # Package templates
├── dotnet/                      # .NET implementation
├── protos/                      # Protocol Buffers (gRPC)
├── docs/                        # General documentation
└── .github/                     # CI/CD workflows
```

## Python Packages Detail

### Core Packages

#### `autogen-core` (Foundation)
**Purpose:** Low-level agent framework based on Actor model

```
autogen-core/
├── src/autogen_core/
│   ├── _agent.py                    # Agent protocol definition
│   ├── _base_agent.py               # Base agent implementation
│   ├── _routed_agent.py             # Decorator-based routing (519 lines)
│   ├── _single_threaded_agent_runtime.py  # Main runtime (1,030 lines)
│   ├── _agent_id.py                 # Agent identification
│   ├── _message_context.py          # Message metadata
│   ├── _subscription.py             # Subscription system
│   ├── _topic.py                    # Pub/sub topics
│   ├── _serialization.py            # Protobuf/JSON serialization
│   ├── _component_config.py         # Component configuration (362 lines)
│   ├── _intervention.py             # Message interception
│   ├── _telemetry/                  # OpenTelemetry integration
│   ├── code_executor/               # Code execution abstractions
│   ├── models/                      # LLM client interfaces
│   ├── model_context/               # Context management strategies
│   ├── tools/                       # Tool abstractions
│   ├── memory/                      # Memory interfaces
│   └── logging.py                   # Structured logging
└── tests/                           # 15 test files
```

#### `autogen-agentchat` (High-Level API)
**Purpose:** Simplified API for rapid multi-agent prototyping

```
autogen-agentchat/
├── src/autogen_agentchat/
│   ├── agents/                      # Pre-built agents
│   │   ├── _assistant_agent.py      # LLM assistant (78KB)
│   │   ├── _code_executor_agent.py  # Code execution
│   │   ├── _user_proxy_agent.py     # Human-in-the-loop
│   │   ├── _society_of_mind_agent.py
│   │   └── _message_filter_agent.py
│   ├── teams/                       # Multi-agent orchestration
│   │   └── _group_chat/
│   │       ├── _round_robin_group_chat.py
│   │       ├── _selector_group_chat.py
│   │       ├── _swarm_group_chat.py
│   │       ├── _magentic_one_group_chat.py
│   │       └── _digraph*.py         # Graph-based workflows
│   ├── base/                        # Core abstractions
│   │   ├── _chat_agent.py           # ChatAgent protocol
│   │   ├── _team.py                 # Team protocol
│   │   ├── _task.py                 # TaskResult
│   │   ├── _termination.py          # Termination conditions
│   │   └── _handoff.py              # Agent handoffs
│   ├── tools/                       # AgentTool, TeamTool
│   ├── conditions/                  # Termination conditions
│   ├── state/                       # State management
│   ├── ui/                          # UI utilities
│   └── messages.py                  # Message types (24KB)
└── tests/                           # 17 test files
```

#### `autogen-ext` (Extensions)
**Purpose:** First-party implementations of components

```
autogen-ext/
├── src/autogen_ext/
│   ├── models/                      # LLM client implementations
│   │   ├── openai/                  # OpenAI ChatCompletion
│   │   ├── anthropic/               # Claude API
│   │   ├── azure/                   # Azure OpenAI/AI Inference
│   │   ├── ollama/                  # Local LLM
│   │   ├── llama_cpp/               # C++ LLM backend
│   │   ├── gemini/                  # Google Gemini
│   │   ├── cache/                   # Response caching
│   │   └── replay/                  # Response replay
│   ├── code_executors/              # Code execution backends
│   │   ├── local/                   # Local Python
│   │   ├── jupyter/                 # Jupyter kernel
│   │   ├── docker/                  # Docker containers
│   │   └── azure/                   # Azure execution
│   ├── tools/                       # Tool implementations
│   │   ├── mcp/                     # Model Context Protocol
│   │   ├── code_execution/
│   │   ├── langchain/               # LangChain integration
│   │   ├── graphrag/                # GraphRAG
│   │   └── http/                    # HTTP tools
│   ├── agents/                      # Specialized agents
│   │   ├── web_surfer/              # Playwright-based
│   │   ├── file_surfer/             # File handling
│   │   ├── video_surfer/            # Video analysis
│   │   └── magentic_one/            # MagenticOne system
│   ├── memory/                      # Memory implementations
│   ├── runtimes/grpc/               # Distributed runtime
│   └── cache_store/                 # Redis, DiskCache
└── tests/                           # 26+ test files
```

### Application Packages

#### `autogen-studio`
**Purpose:** No-code GUI for building agents

```
autogen-studio/
├── autogenstudio/
│   ├── cli.py                       # Command-line interface
│   ├── web/                         # FastAPI backend
│   │   ├── config.py                # Configuration
│   │   └── routes/                  # API endpoints
│   ├── database/                    # SQLModel + SQLAlchemy
│   └── version.py
└── frontend/                        # Gatsby + React
    ├── src/
    └── gatsby-config.js
```

#### `magentic-one-cli`
**Purpose:** CLI for running MagenticOne multi-agent system

#### `agbench`
**Purpose:** Benchmarking suite for agent evaluation

```
agbench/
├── src/
│   └── agbench/
│       ├── run_cmd.py               # Run benchmarks
│       └── tabulate_cmd.py          # Analyze results
└── benchmarks/                      # Benchmark definitions
    ├── HumanEval/
    └── AssistantBench/
```

### Support Packages

- `autogen-test-utils` - Shared testing utilities
- `component-schema-gen` - Schema generation tools
- `pyautogen` - Legacy compatibility wrapper

## Samples Directory

```
python/samples/
├── agentchat_azure_postgresql/      # Azure integration
├── agentchat_chainlit/              # Chainlit UI
├── agentchat_chess_game/            # Chess playing agents
├── agentchat_dspy/                  # DSPy integration
├── agentchat_fastapi/               # FastAPI integration
├── agentchat_graphrag/              # GraphRAG example
├── agentchat_streamlit/             # Streamlit UI
├── core_async_human_in_the_loop/    # Human interaction
├── core_grpc_worker_runtime/        # Distributed example
├── gitty/                           # Git automation
└── task_centric_memory/             # Memory examples
```

## Configuration Files

| File | Purpose |
|------|---------|
| `python/pyproject.toml` | Root workspace configuration |
| `python/uv.lock` | Dependency lockfile (1MB+) |
| `python/shared_tasks.toml` | Shared poe task definitions |
| `.github/workflows/` | CI/CD pipeline definitions |
| `protos/*.proto` | gRPC service definitions |

## Documentation Structure

```
python/docs/
├── src/
│   ├── conf.py                      # Sphinx configuration
│   ├── user-guide/                  # User documentation
│   │   ├── agentchat-user-guide/
│   │   ├── core-user-guide/
│   │   └── extensions-user-guide/
│   └── _apidoc_templates/           # API doc templates
└── drawio/                          # Architecture diagrams
```

## Lines of Code by Package

| Package | Approx. Lines | Description |
|---------|--------------|-------------|
| autogen-core | 8,500 | Foundation framework |
| autogen-agentchat | 12,000 | High-level API |
| autogen-ext | 25,000 | Extensions library |
| autogen-studio | 6,000 | No-code GUI |
| Total | ~52,000 | Python source only |
