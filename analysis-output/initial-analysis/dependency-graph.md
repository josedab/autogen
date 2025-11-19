# AutoGen Dependency Graph

**Commit SHA:** `13e144e5476a76ca0d76bf4f07a6401d133a03ed`

## Package Dependency Hierarchy

```
┌─────────────────────────────────────────────────────────────┐
│                    APPLICATIONS                              │
├─────────────────────────────────────────────────────────────┤
│  autogen-studio    magentic-one-cli    agbench             │
│       │                  │                │                 │
│       └──────────────────┼────────────────┘                 │
│                          ▼                                  │
├─────────────────────────────────────────────────────────────┤
│                    HIGH-LEVEL API                           │
├─────────────────────────────────────────────────────────────┤
│                  autogen-agentchat                          │
│                          │                                  │
│                          ▼                                  │
├─────────────────────────────────────────────────────────────┤
│                    EXTENSIONS                               │
├─────────────────────────────────────────────────────────────┤
│                    autogen-ext                              │
│                          │                                  │
│                          ▼                                  │
├─────────────────────────────────────────────────────────────┤
│                    FOUNDATION                               │
├─────────────────────────────────────────────────────────────┤
│                    autogen-core                             │
│                          │                                  │
│                          ▼                                  │
├─────────────────────────────────────────────────────────────┤
│                 EXTERNAL DEPENDENCIES                       │
├─────────────────────────────────────────────────────────────┤
│  pydantic  protobuf  opentelemetry  pillow  typing-ext     │
└─────────────────────────────────────────────────────────────┘
```

## Internal Package Dependencies

### autogen-core (Foundation)
```
Dependencies: None (base package)
Dependents:
  ├── autogen-agentchat
  ├── autogen-ext
  ├── autogen-studio
  ├── magentic-one-cli
  └── agbench
```

### autogen-agentchat (High-Level API)
```
Dependencies:
  └── autogen-core==0.7.5

Dependents:
  ├── autogen-ext [web-surfer, file-surfer, magentic-one]
  ├── autogen-studio
  └── magentic-one-cli
```

### autogen-ext (Extensions)
```
Dependencies:
  └── autogen-core==0.7.5

Optional Dependencies (by feature):
  ├── [openai] → openai, tiktoken, aiofiles
  ├── [anthropic] → anthropic
  ├── [azure] → azure-ai-inference, azure-identity, azure-core
  ├── [ollama] → ollama, tiktoken
  ├── [docker] → docker, asyncio_atexit
  ├── [web-surfer] → autogen-agentchat, playwright, magika
  ├── [grpc] → grpcio
  └── [mcp] → mcp
```

## External Dependency Map

### Core Runtime Dependencies
```
autogen-core
├── pydantic >= 2.10.0
│   └── pydantic-core, typing-extensions
├── protobuf ~= 5.29.3
├── opentelemetry-api >= 1.34.1
├── pillow >= 11.0.0
├── typing-extensions >= 4.0.0
└── jsonref ~= 1.1.0
```

### LLM Provider Dependencies
```
Models (autogen-ext)
├── openai >= 1.93
│   ├── httpx
│   └── tiktoken >= 0.8.0
├── anthropic >= 0.48
│   └── httpx
├── azure-ai-inference >= 1.0.0b9
│   └── azure-core
├── ollama >= 0.4.7
│   └── httpx
├── google-genai >= 1.0.0
└── llama-cpp-python >= 0.3.8
```

### Code Execution Dependencies
```
Code Executors
├── docker ~= 7.0
│   └── asyncio_atexit >= 1.0.1
├── ipykernel >= 6.29.5
├── nbclient >= 0.10.2
└── websockets >= 15.0.1 (Docker Jupyter)
```

### Web/Agent Dependencies
```
Web Surfer
├── playwright >= 1.48.0
├── magika >= 0.6.1rc2
└── markitdown[all] ~= 0.1.0a3

Video Surfer
├── opencv-python >= 4.5
├── ffmpeg-python
└── openai-whisper
```

### Memory/Storage Dependencies
```
Memory Systems
├── chromadb >= 1.0.0
├── redis >= 5.2.1
├── mem0ai >= 0.1.98
├── neo4j >= 5.25.0
└── diskcache >= 5.6.3
```

### Integration Dependencies
```
Integrations
├── semantic-kernel >= 1.17.1
├── langchain_core ~= 0.3.3
├── graphrag >= 2.3.0
└── mcp >= 1.11.0
```

## Dependency Version Pinning Strategy

### Strict Pinning (~=)
Used for stability-critical dependencies:
- `protobuf ~= 5.29.3`
- `grpcio ~= 1.70.0`
- `docker ~= 7.0`
- `markitdown[all] ~= 0.1.0a3`

### Minimum Version (>=)
Used for most dependencies:
- `pydantic >= 2.10.0`
- `openai >= 1.93`
- `playwright >= 1.48.0`

### Maximum Version (<)
Used to prevent breaking changes:
- `pydantic < 3.0.0`

## Build & Development Dependencies

### Build System
```
Build
├── hatchling (build backend)
└── hatch (build tool)
```

### Testing
```
Test Dependencies
├── pytest >= 6.0
├── pytest-asyncio
├── pytest-cov
├── pytest-xdist
└── autogen_test_utils
```

### Code Quality
```
Quality Tools
├── ruff (lint + format)
├── mypy (type checking)
├── pyright (type checking)
└── codecov (coverage)
```

### Documentation
```
Docs
├── sphinx
├── myst-nb
├── sphinx-design
├── pydata-sphinx-theme
└── sphinxcontrib-autodoc-pydantic
```

## Dependency Health Assessment

### Recently Updated (Active)
- `openai` - Very active development
- `pydantic` - v2 stable, active
- `playwright` - Regular updates
- `grpcio` - Stable, maintained

### Stable (Low Risk)
- `protobuf` - Google maintained
- `pillow` - Long-term support
- `redis` - Well established

### Monitor (Potential Issues)
- `markitdown` - Alpha version (0.1.0a3)
- `magika` - RC version (0.6.1rc2)
- `azure-ai-inference` - Beta (1.0.0b9)

### Optional Heavy Dependencies
Consider carefully before including:
- `semantic-kernel` - Large dependency tree
- `graphrag` - Pulls in many ML libs
- `opencv-python` - Large binary

## Security Considerations

### Known Vulnerability Patterns
1. **httpx** (used by openai/anthropic) - Monitor for CVEs
2. **pillow** - Image processing, regular security updates
3. **protobuf** - Serialization, monitor for CVEs

### Recommended Actions
```bash
# Regular security audits
pip-audit

# Check for outdated
pip list --outdated

# Verify licenses
pip-licenses
```

## Upgrade Path Recommendations

### Safe to Upgrade
- `pydantic` (within 2.x)
- `pytest` and plugins
- `ruff`

### Test Carefully
- `openai` - API changes
- `anthropic` - API changes
- `grpcio` - Binary compatibility

### Breaking Change Risk
- `pydantic` 2.x → 3.x
- `protobuf` major versions
- `playwright` major versions
