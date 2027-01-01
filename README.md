<!-- markdownlint-disable MD033 MD041 MD060 -->
<p align="center">
  <a href="https://github.com/docxology/codomyrmex/actions/workflows/documentation.yml"><img src="https://github.com/docxology/codomyrmex/actions/workflows/documentation.yml/badge.svg" alt="Documentation"></a>
  <br>
  <a href="https://github.com/docxology/codomyrmex/releases/latest"><img src="https://img.shields.io/github/v/release/docxology/codomyrmex?label=Codomyrmex&amp;style=for-the-badge" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Modules-132-green?style=for-the-badge" alt="Modules">
  <img src="https://img.shields.io/badge/MCP_Runtime-622-orange?style=for-the-badge" alt="MCP runtime tools">
  <img src="https://img.shields.io/badge/Zero--Mock-policy-brightgreen?style=for-the-badge" alt="Zero Mock policy">
  <img src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge" alt="License">
  <br>
  <a href="https://github.com/docxology/codomyrmex/stargazers"><img src="https://img.shields.io/github/stars/docxology/codomyrmex?style=flat-square&color=gold" alt="Stars"></a>
  <a href="https://github.com/docxology/codomyrmex/network/members"><img src="https://img.shields.io/github/forks/docxology/codomyrmex?style=flat-square&color=blue" alt="Forks"></a>
  <a href="https://github.com/docxology/codomyrmex/commits/main"><img src="https://img.shields.io/github/last-commit/docxology/codomyrmex?style=flat-square&color=green" alt="Last Commit"></a>
  <a href="https://github.com/docxology/codomyrmex/issues"><img src="https://img.shields.io/github/issues/docxology/codomyrmex?style=flat-square&color=orange" alt="Issues"></a>
  <img src="https://img.shields.io/github/repo-size/docxology/codomyrmex?style=flat-square&color=lightgrey" alt="Repo Size">
  <img src="https://img.shields.io/badge/python-≥3.11-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/code%20style-ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black" alt="Ruff">
  <img src="https://img.shields.io/badge/types-ty-blue?style=flat-square" alt="ty">
  <img src="https://img.shields.io/badge/tests-37%2C469-brightgreen?style=flat-square" alt="Tests">
</p>

# 🐜 Codomyrmex

> **A comprehensive, modular, agentic Python ecosystem for software engineering, personal AI infrastructure, and multi-agent orchestration.**

Codomyrmex is a modular library of **132 top-level modules** under `src/codomyrmex/` spanning AI agents, cloud infrastructure, security, finance, multimedia, and more. The count is honest (every directory has an `__init__.py`) — roughly **25 modules are substantial production surfaces** (agents, llm, cloud, security, coding, documentation, orchestrator, etc.), **~75 are legitimate but narrower utilities**, and **~30 are teaching/exploratory modules** (dpo, nas, ssm, softmax_opt, etc.) that demonstrate techniques rather than ship production workflows. A documented **Zero-Mock** policy governs the active test suites, while the measured quality gates and inventory describe what was actually checked in a given run; they do not imply that every method is complete or production-safe. In the complete locked dependency profile, the ecosystem exposes **622** runtime MCP tools in the generated manifest and **632** production `@mcp_tool` decorator lines in Python sources for Claude, Gemini, GPT, and any Model Context Protocol client ([docs/reference/inventory.md](docs/reference/inventory.md)). It includes **3,000+ Python files**, **37,469** collected tests (`uv run --locked --all-extras --group docs python scripts/doc_inventory.py --pytest`), **1,258** Markdown files under `docs/`, and **37** tracked workflow definitions (`.github/workflows/*.yml`). These are measured snapshot values for that dependency profile; refresh the linked inventory before treating them as current.

## Technical report

The source-bound Codomyrmex v1.3.0 technical report is archived as a Zenodo record family: [concept DOI 10.5281/zenodo.21750800](https://doi.org/10.5281/zenodo.21750800), [version DOI 10.5281/zenodo.21750801](https://doi.org/10.5281/zenodo.21750801), and [GitHub release `v1.3.0-paper`](https://github.com/docxology/codomyrmex/releases/tag/v1.3.0-paper). The report documents implementation contracts and controlled fixtures; it does not claim external effectiveness, calibration, or production safety.

[Quick start](#-quick-start) · [Documentation](docs/README.md) · [Local graph verification](docs/verification/README.md) · [GitHub landing guide](.github/README.md)

---

## 📋 Table of Contents

- [Documentation Hub](#-documentation-hub)
- [System Architecture](#-system-architecture)
- [Module Inventory](#️-complete-module-inventory)
- [Module Dependency Architecture](#-module-dependency-architecture)
- [Agent Orchestration Pipeline](#-agent-orchestration-pipeline)
- [Project Structure](#️-project-structure)
- [Aggregate Statistics](#-aggregate-statistics)
- [LLM Provider Matrix](#-llm-provider-matrix)
- [Agent Dispatch Architecture](#-agent-dispatch-architecture)
- [Testing Philosophy](#-testing-philosophy)
- [Configuration Architecture](#️-configuration-architecture)
- [Personal AI Dashboard](#-personal-ai-dashboard)
- [Quick Start](#-quick-start)
- [Documentation Standards](#-documentation-standards)
- [GitHub Actions Workflows](#️-github-directory-overview)
- [License](#-license)

---

## ✨ Why Codomyrmex?

| | |
|---|---|
| 🧩 **132 Top-Level Modules** | Packages under `src/codomyrmex/` — modular interfaces with scoped zero-mock tests |
| 🤖 **622 Runtime MCP Tools** | Complete locked dependency profile; 632 source `@mcp_tool` decorator lines; see [inventory](docs/reference/inventory.md) |
| 🧪 **37,469 Collected Tests** | Complete locked dependency profile; `uv run --locked --all-extras --group docs python scripts/doc_inventory.py --pytest`; zero-mock policy |
| 🔒 **Security First** | GitGuardian, SBOM, GGSHIELD pre-commit, detect-secrets integration |
| 🎛️ **13+ Agent Providers** | Claude, Gemini, GPT-4o, DeepSeek, Mistral, Jules, Codex, Pi, and more |
| 🔬 **ML Research Ready** | LoRA, RLHF, DPO, distillation, quantization, NAS, Mamba SSM, autograd |
| 🏠 **Personal AI Infrastructure** | Email, calendar, finance, wallet, dashboard — full PAI toolbox |
| 📦 **PyPI Ready** | `uv build` + `twine check` verified, Python 3.11–3.14 |
| **Local setup** | Install the locked base environment and check its package metadata before choosing feature-specific dependencies |

---

## 📚 Documentation Hub

### Top-Level Documents

| Document | Description |
|:---|:---|
| [**docs/README.md**](docs/README.md) | Documentation home — full directory guide |
| [**docs/ARCHITECTURE.md**](docs/ARCHITECTURE.md) | System architecture, dependency layers, design patterns |
| [**docs/AGENTS.md**](docs/AGENTS.md) | Agent coordination rules and autonomous workflows |
| [**docs/SPEC.md**](docs/SPEC.md) | Technical specification, API contracts, schemas |
| [**docs/PAI.md**](docs/PAI.md) | Personal AI Infrastructure integration reference |
| [**docs/PAI_DASHBOARD.md**](docs/PAI_DASHBOARD.md) | PAI dashboard GUI reference and tab guide |
| [**docs/index.md**](docs/index.md) | MkDocs site index and navigation entry point |
| [**TODO.md**](TODO.md) | Authoritative backlog — what to do next (single source of truth for open work) |

### Documentation Directories

| Directory | Files | Description |
|:---|:---:|:---|
| [**docs/getting-started/**](docs/getting-started/) | 9 | Quick start, installation, setup, tutorials |
| [**docs/development/**](docs/development/) | 10 | Dev environment, testing strategy, contribution guides |
| [**docs/reference/**](docs/reference/) | 16 | API reference, CLI reference, troubleshooting |
| [**docs/modules/**](docs/modules/) | 132 pkgs | Per-module documentation (README, SPEC, AGENTS, PAI per module) |
| [**docs/agents/**](docs/agents/) | 118 | Agent rules, coordination, per-provider docs (mirror `src/codomyrmex/agents/`) |
| [**docs/integration/**](docs/integration/) | 11 | External service integration (Google, GitHub, etc.) |
| [**docs/deployment/**](docs/deployment/) | 5 | Production deployment guides and checklists |
| [**docs/security/**](docs/security/) | 11 | Security theory, threat models, audit procedures |
| [**docs/pai/**](docs/pai/) | 10 | PAI dashboard, email, calendar, skill management |
| [**docs/bio/**](docs/bio/) | 15 | Biological & myrmecological perspectives |
| [**docs/cognitive/**](docs/cognitive/) | 11 | Cognitive science & engineering perspectives |
| [**docs/agi/**](docs/agi/) | 14 | AGI theory, emergence, recursive self-improvement |
| [**docs/compliance/**](docs/compliance/) | 5 | Audit reports, policy compliance, SOC2 |
| [**docs/examples/**](docs/examples/) | 8 | Code examples, integration demos, walkthroughs |
| [**docs/project/**](docs/project/) | 9 | Architecture, roadmap, contributing, governance |
| [**docs/project_orchestration/**](docs/project_orchestration/) | 11 | Multi-project workflow guides and pipelines |
| [**docs/skills/**](docs/skills/) | 9 | Skill system lifecycle, governance, authoring |
| [**docs/plans/**](docs/plans/) | 6 | Implementation plans and integration roadmaps |

---

## 📐 System Architecture

```mermaid
graph TB
    subgraph Core["🧠 Core Intelligence"]
        LLM["LLM Subsystem"]
        Agents["Agent Framework"]
        Cerebrum["Cerebrum Reasoning"]
        Orchestrator["Orchestrator"]
        MCP["Model Context Protocol"]
    end

    subgraph AI["🤖 AI & ML"]
        EvolutionaryAI["Evolutionary AI"]
        GraphRAG["Graph RAG"]
        PromptEng["Prompt Engineering"]
        VectorStore["Vector Store"]
        Coding["Coding Agents"]
        Skills["Skills Engine"]
    end

    subgraph Infra["☁️ Infrastructure"]
        Cloud["Cloud (AWS/GCP/Azure)"]
        Containerization["Containerization"]
        CICD["CI/CD Automation"]
        Deployment["Deployment"]
        EdgeComputing["Edge Computing"]
        Networking["Networking"]
    end

    subgraph Data["💾 Data & Storage"]
        DB["Database Management"]
        Cache["Cache Layer"]
        DataLineage["Data Lineage"]
        Serialization["Serialization"]
        Documents["Documents"]
        FeatureStore["Feature Store"]
    end

    subgraph Security["🔒 Security"]
        Auth["Authentication"]
        Crypto["Cryptography"]
        Encryption["Encryption"]
        Privacy["Privacy"]
        Defense["Defense"]
        Identity["Identity"]
    end

    subgraph Media["🎨 Multimedia"]
        Audio["Audio"]
        Video["Video"]
        Multimodal["Multimodal"]
        DataViz["Data Visualization"]
        Meme["Meme Generator"]
    end

    subgraph PAI["🏠 Personal AI"]
        Email["Email"]
        Calendar["Calendar"]
        Finance["Finance"]
        Wallet["Wallet"]
        Website["Website"]
        PAIDash["PAI Dashboard"]
    end

    subgraph DevTools["🛠️ Developer Tools"]
        CLI["CLI"]
        IDE["IDE Integration"]
        GitOps["Git Operations"]
        GitAnalysis["Git Analysis"]
        TreeSitter["Tree-sitter"]
        StaticAnalysis["Static Analysis"]
        Terminal["Terminal Interface"]
    end

    Core --> AI
    Core --> Infra
    Core --> Data
    Core --> Security
    Core --> Media
    Core --> PAI
    Core --> DevTools

    LLM --> Agents
    Agents --> Orchestrator
    Orchestrator --> MCP
    MCP --> Skills
```

---

## 🗂️ Complete Module Inventory

> Every module links directly to its **source**, **docs**, **config**, and **scripts** directories.
> 132 top-level modules across 10 capability layers — from foundation utilities to ML training primitives.

### 🧠 Core Intelligence Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`agents`](src/codomyrmex/agents/) | 285 | 154 | [📖](docs/modules/agents/) | [⚙️](config/agents/config.yaml) | [📜](scripts/agents/) | Multi-provider agent framework (Gemini, Claude, OpenAI, Jules) |
| [`cerebrum`](src/codomyrmex/cerebrum/) | 37 | 16 | [📖](docs/modules/cerebrum/) | [⚙️](config/cerebrum/config.yaml) | [📜](scripts/cerebrum/) | Cognitive reasoning engine with chain-of-thought & decision trees |
| [`llm`](src/codomyrmex/llm/) | 65 | 38 | [📖](docs/modules/llm/) | [⚙️](config/llm/config.yaml) | [📜](scripts/llm/) | LLM subsystem with OpenRouter, Gemini 2.5 Pro, streaming |
| [`orchestrator`](src/codomyrmex/orchestrator/) | 66 | 24 | [📖](docs/modules/orchestrator/) | [⚙️](config/orchestrator/config.yaml) | [📜](scripts/orchestrator/) | Workflow engine, pipeline execution, parallel orchestration |
| [`model_context_protocol`](src/codomyrmex/model_context_protocol/) | 29 | 15 | [📖](docs/modules/model_context_protocol/) | [⚙️](config/model_context_protocol/config.yaml) | [📜](scripts/model_context_protocol/) | MCP tool server, bridge, and protocol implementation |
| [`prompt_engineering`](src/codomyrmex/prompt_engineering/) | 10 | 12 | [📖](docs/modules/prompt_engineering/) | [⚙️](config/prompt_engineering/config.yaml) | [📜](scripts/prompt_engineering/) | Template management, prompt optimization, few-shot patterns |
| [`skills`](src/codomyrmex/skills/) | 26 | 17 | [📖](docs/modules/skills/) | [⚙️](config/skills/config.yaml) | [📜](scripts/skills/) | Extensible skill registry and execution engine |
| [`colony_kernel`](src/codomyrmex/colony_kernel/) | 43 | 26 | [📖](docs/modules/colony_kernel/) | [⚙️](config/colony_kernel/) | — | Stigmergic colony control plane: pheromone field, actuation gate, consequence memory, role/trust adaptation |

### 🤖 AI & Machine Learning Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`coding`](src/codomyrmex/coding/) | 70 | 31 | [📖](docs/modules/coding/) | [⚙️](config/coding/config.yaml) | [📜](scripts/coding/) | Code generation, refactoring, analysis, and review agents |
| [`evolutionary_ai`](src/codomyrmex/evolutionary_ai/) | 14 | 8 | [📖](docs/modules/evolutionary_ai/) | [⚙️](config/evolutionary_ai/config.yaml) | [📜](scripts/evolutionary_ai/) | Genetic algorithms, fitness, selection, genome operators |
| [`graph_rag`](src/codomyrmex/graph_rag/) | 6 | 7 | [📖](docs/modules/graph_rag/) | [⚙️](config/graph_rag/config.yaml) | [📜](scripts/graph_rag/) | Graph-based retrieval-augmented generation |
| [`vector_store`](src/codomyrmex/vector_store/) | 7 | 8 | [📖](docs/modules/vector_store/) | [⚙️](config/vector_store/config.yaml) | [📜](scripts/vector_store/) | Embedding storage, similarity search, FAISS/ChromaDB |
| [`bio_simulation`](src/codomyrmex/bio_simulation/) | 13 | 7 | [📖](docs/modules/bio_simulation/) | [⚙️](config/bio_simulation/config.yaml) | [📜](scripts/bio_simulation/) | Biological colony simulation and genomic population models |
| [`simulation`](src/codomyrmex/simulation/) | 4 | 4 | [📖](docs/modules/simulation/) | [⚙️](config/simulation/config.yaml) | [📜](scripts/simulation/) | General-purpose simulation framework |
| [`quantum`](src/codomyrmex/quantum/) | 7 | 5 | [📖](docs/modules/quantum/) | [⚙️](config/quantum/config.yaml) | [📜](scripts/quantum/) | Quantum computing abstractions and circuit simulation |
| [`fpf`](src/codomyrmex/fpf/) | 27 | 14 | [📖](docs/modules/fpf/) | [⚙️](config/fpf/config.yaml) | [📜](scripts/fpf/) | Feed-Parse-Format pipeline (fetch, parse, section export) |

### ☁️ Infrastructure & DevOps Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`cloud`](src/codomyrmex/cloud/) | 83 | 28 | [📖](docs/modules/cloud/) | [⚙️](config/cloud/config.yaml) | [📜](scripts/cloud/) | Multi-cloud SDK (AWS, GCP, Azure, Infomaniak, Coda.io) |
| [`containerization`](src/codomyrmex/containerization/) | 19 | 9 | [📖](docs/modules/containerization/) | [⚙️](config/containerization/config.yaml) | [📜](scripts/containerization/) | Docker/Podman management, image building, registry |
| [`container_optimization`](src/codomyrmex/container_optimization/) | 4 | 3 | [📖](docs/modules/container_optimization/) | [⚙️](config/container_optimization/config.yaml) | [📜](scripts/container_optimization/) | Resource tuning and container performance optimization |
| [`ci_cd_automation`](src/codomyrmex/ci_cd_automation/) | 24 | 12 | [📖](docs/modules/ci_cd_automation/) | [⚙️](config/ci_cd_automation/config.yaml) | [📜](scripts/ci_cd_automation/) | Pipeline building, artifact management, deployment orchestration |
| [`deployment`](src/codomyrmex/deployment/) | 16 | 8 | [📖](docs/modules/deployment/) | [⚙️](config/deployment/config.yaml) | [📜](scripts/deployment/) | Deployment strategies (blue-green, canary, rolling) |
| [`edge_computing`](src/codomyrmex/edge_computing/) | 17 | 6 | [📖](docs/modules/edge_computing/) | [⚙️](config/edge_computing/config.yaml) | [📜](scripts/edge_computing/) | Edge cluster management, scheduling, health monitoring |
| [`networking`](src/codomyrmex/networking/) | 10 | 9 | [📖](docs/modules/networking/) | [⚙️](config/networking/config.yaml) | [📜](scripts/networking/) | HTTP clients, WebSocket, gRPC, service mesh |
| [`networks`](src/codomyrmex/networks/) | 4 | 4 | [📖](docs/modules/networks/) | [⚙️](config/networks/config.yaml) | [📜](scripts/networks/) | Network topology and graph analysis |
| [`cost_management`](src/codomyrmex/cost_management/) | 6 | 3 | [📖](docs/modules/cost_management/) | [⚙️](config/cost_management/config.yaml) | [📜](scripts/cost_management/) | Cloud cost tracking, budget alerts, optimization |

### 💾 Data & Storage Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`database_management`](src/codomyrmex/database_management/) | 22 | 16 | [📖](docs/modules/database_management/) | [⚙️](config/database_management/config.yaml) | [📜](scripts/database_management/) | Multi-DB engine (SQLite, PostgreSQL), migrations, ORM |
| [`cache`](src/codomyrmex/cache/) | 24 | 15 | [📖](docs/modules/cache/) | [⚙️](config/cache/config.yaml) | [📜](scripts/cache/) | Multi-backend caching (Redis, memory, disk), TTL, LRU |
| [`data_lineage`](src/codomyrmex/data_lineage/) | 6 | 3 | [📖](docs/modules/data_lineage/) | [⚙️](config/data_lineage/config.yaml) | [📜](scripts/data_lineage/) | Data flow tracking, lineage graphs, provenance |
| [`serialization`](src/codomyrmex/serialization/) | 7 | 10 | [📖](docs/modules/serialization/) | [⚙️](config/serialization/config.yaml) | [📜](scripts/serialization/) | JSON, YAML, MessagePack, Protobuf serialization |
| [`documents`](src/codomyrmex/documents/) | 39 | 16 | [📖](docs/modules/documents/) | [⚙️](config/documents/config.yaml) | [📜](scripts/documents/) | Document processing (PDF, HTML, CSV, XML, Markdown) |
| [`feature_store`](src/codomyrmex/feature_store/) | 6 | 5 | [📖](docs/modules/feature_store/) | [⚙️](config/feature_store/config.yaml) | [📜](scripts/feature_store/) | ML feature registry, versioning, and serving |
| [`agentic_memory`](src/codomyrmex/agentic_memory/) | 53 | 47 | [📖](docs/modules/agentic_memory/) | [⚙️](config/agentic_memory/config.yaml) | [📜](scripts/agentic_memory/) | Long-term agent memory, retrieval, and knowledge graphs |
| [`model_ops`](src/codomyrmex/model_ops/) | 22 | 13 | [📖](docs/modules/model_ops/) | [⚙️](config/model_ops/config.yaml) | [📜](scripts/model_ops/) | ML model lifecycle, registry, versioning |

### 🔒 Security & Identity Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`security`](src/codomyrmex/security/) | 51 | 33 | [📖](docs/modules/security/) | [⚙️](config/security/config.yaml) | [📜](scripts/security/) | Threat detection, vulnerability scanning, audit trails |
| [`auth`](src/codomyrmex/auth/) | 14 | 7 | [📖](docs/modules/auth/) | [⚙️](config/auth/config.yaml) | [📜](scripts/auth/) | OAuth, API key, JWT, RBAC authentication |
| [`crypto`](src/codomyrmex/crypto/) | 37 | 27 | [📖](docs/modules/crypto/) | [⚙️](config/crypto/config.yaml) | [📜](scripts/crypto/) | Cryptographic primitives, hashing, key management |
| [`encryption`](src/codomyrmex/encryption/) | 13 | 4 | [📖](docs/modules/encryption/) | [⚙️](config/encryption/config.yaml) | [📜](scripts/encryption/) | AES-GCM, signing, KDF, HMAC, key rotation |
| [`privacy`](src/codomyrmex/privacy/) | 5 | 5 | [📖](docs/modules/privacy/) | [⚙️](config/privacy/config.yaml) | [📜](scripts/privacy/) | PII detection, data anonymization, compliance |
| [`identity`](src/codomyrmex/identity/) | 6 | 6 | [📖](docs/modules/identity/) | [⚙️](config/identity/config.yaml) | [📜](scripts/identity/) | Digital identity, persona management, biocognitive auth |
| [`wallet`](src/codomyrmex/wallet/) | 18 | 7 | [📖](docs/modules/wallet/) | [⚙️](config/wallet/config.yaml) | [📜](scripts/wallet/) | Cryptocurrency wallet, key storage, transaction signing |

### 🎨 Multimedia & Visualization Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`audio`](src/codomyrmex/audio/) | 22 | 13 | [📖](docs/modules/audio/) | [⚙️](config/audio/config.yaml) | [📜](scripts/audio/) | TTS (edge-tts, pyttsx3), audio processing, transcription |
| [`video`](src/codomyrmex/video/) | 15 | 8 | [📖](docs/modules/video/) | [⚙️](config/video/config.yaml) | [📜](scripts/video/) | Video processing, frame extraction, Veo 2.0 generation |
| [`multimodal`](src/codomyrmex/multimodal/) | 3 | 4 | [📖](docs/modules/multimodal/) | [⚙️](config/multimodal/config.yaml) | [📜](scripts/multimodal/) | Imagen 3 image generation, multi-modal AI pipelines |
| [`data_visualization`](src/codomyrmex/data_visualization/) | 79 | 28 | [📖](docs/modules/data_visualization/) | [⚙️](config/data_visualization/config.yaml) | [📜](scripts/data_visualization/) | Matplotlib, Plotly, chart generation, dashboards |
| [`meme`](src/codomyrmex/meme/) | 58 | 19 | [📖](docs/modules/meme/) | [⚙️](config/meme/config.yaml) | [📜](scripts/meme/) | Meme generation, template engine, social media formatting |
| [`spatial`](src/codomyrmex/spatial/) | 18 | 8 | [📖](docs/modules/spatial/) | [⚙️](config/spatial/config.yaml) | [📜](scripts/spatial/) | 3D/4D geometry, coordinate transforms, physics and rendering |

> **Note:** Geospatial/GIS functionality (CRS, projections, H3, GeoPandas) lives in **GEO-INFER**, not in `spatial/`.

### 🏠 Personal AI (PAI) Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`email`](src/codomyrmex/email/) | 14 | 8 | [📖](docs/modules/email/) | [⚙️](config/email/config.yaml) | [📜](scripts/email/) | Gmail, AgentMail providers, SMTP, IMAP |
| [`calendar_integration`](src/codomyrmex/calendar_integration/) | 6 | 3 | [📖](docs/modules/calendar_integration/) | [⚙️](config/calendar_integration/config.yaml) | [📜](scripts/calendar_integration/) | Google Calendar CRUD, event management, scheduling |
| [`finance`](src/codomyrmex/finance/) | 13 | 5 | [📖](docs/modules/finance/) | [⚙️](config/finance/config.yaml) | [📜](scripts/finance/) | Ledger, payroll, forecasting, tax calculation |
| [`website`](src/codomyrmex/website/) | 18 | 23 | [📖](docs/modules/website/) | [⚙️](config/website/config.yaml) | [📜](scripts/website/) | PAI dashboard server, health monitoring, proxying |
| [`market`](src/codomyrmex/market/) | 5 | 4 | [📖](docs/modules/market/) | [⚙️](config/market/config.yaml) | [📜](scripts/market/) | Market data, trading signals, portfolio analysis |
| [`logistics`](src/codomyrmex/logistics/) | 31 | 10 | [📖](docs/modules/logistics/) | [⚙️](config/logistics/config.yaml) | [📜](scripts/logistics/) | Task routing, supply chain, resource allocation |
| [`relations`](src/codomyrmex/relations/) | 19 | 7 | [📖](docs/modules/relations/) | [⚙️](config/relations/config.yaml) | [📜](scripts/relations/) | Contact management, relationship mapping, CRM |
| [`physical_management`](src/codomyrmex/physical_management/) | 10 | 7 | [📖](docs/modules/physical_management/) | [⚙️](config/physical_management/config.yaml) | [📜](scripts/physical_management/) | IoT device tracking, physical asset management |

### 🛠️ Developer Tooling Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`cli`](src/codomyrmex/cli/) | 26 | 7 | [📖](docs/modules/cli/) | [⚙️](config/cli/config.yaml) | [📜](scripts/cli/) | Rich CLI with subcommands for all modules |
| [`ide`](src/codomyrmex/ide/) | 20 | 12 | [📖](docs/modules/ide/) | [⚙️](config/ide/config.yaml) | [📜](scripts/ide/) | VS Code, Cursor, Antigravity IDE integrations |
| [`git_operations`](src/codomyrmex/git_operations/) | 34 | 22 | [📖](docs/modules/git_operations/) | [⚙️](config/git_operations/config.yaml) | [📜](scripts/git_operations/) | Full Git CLI wrapper (branch, merge, stash, submodules) |
| [`git_analysis`](src/codomyrmex/git_analysis/) | 5 | 5 | [📖](docs/modules/git_analysis/) | [⚙️](config/git_analysis/config.yaml) | [📜](scripts/git_analysis/) | Commit analysis, contributor stats, code churn |
| [`tree_sitter`](src/codomyrmex/tree_sitter/) | 12 | 2 | [📖](docs/modules/tree_sitter/) | [⚙️](config/tree_sitter/config.yaml) | [📜](scripts/tree_sitter/) | AST parsing, code navigation, structural queries |
| [`static_analysis`](src/codomyrmex/static_analysis/) | 4 | 9 | [📖](docs/modules/static_analysis/) | [⚙️](config/static_analysis/config.yaml) | [📜](scripts/static_analysis/) | Linting, complexity metrics, dead code detection |
| [`terminal_interface`](src/codomyrmex/terminal_interface/) | 18 | 6 | [📖](docs/modules/terminal_interface/) | [⚙️](config/terminal_interface/config.yaml) | [📜](scripts/terminal_interface/) | Rich terminal UI, ANSI rendering, interactive prompts |
| [`scrape`](src/codomyrmex/scrape/) | 12 | 12 | [📖](docs/modules/scrape/) | [⚙️](config/scrape/config.yaml) | [📜](scripts/scrape/) | Web scraping, HTML parsing, sitemap crawling |
| [`search`](src/codomyrmex/search/) | 6 | 4 | [📖](docs/modules/search/) | [⚙️](config/search/config.yaml) | [📜](scripts/search/) | Full-text search, fuzzy matching, regex search |

### ⚙️ Configuration & Operations Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`config_management`](src/codomyrmex/config_management/) | 17 | 16 | [📖](docs/modules/config_management/) | [⚙️](config/config_management/config.yaml) | [📜](scripts/config_management/) | Hierarchical config loading, validation, hot-reload |
| [`config_monitoring`](src/codomyrmex/config_monitoring/) | 4 | 3 | [📖](docs/modules/config_monitoring/) | [⚙️](config/config_monitoring/config.yaml) | [📜](scripts/config_monitoring/) | Configuration drift detection and alerting |
| [`config_audits`](src/codomyrmex/config_audits/) | 5 | 4 | [📖](docs/modules/config_audits/) | [⚙️](config/config_audits/config.yaml) | [📜](scripts/config_audits/) | Configuration compliance auditing and rule engine |
| [`environment_setup`](src/codomyrmex/environment_setup/) | 5 | 5 | [📖](docs/modules/environment_setup/) | [⚙️](config/environment_setup/config.yaml) | [📜](scripts/environment_setup/) | Dependency resolution, environment validation |
| [`logging_monitoring`](src/codomyrmex/logging_monitoring/) | 17 | 6 | [📖](docs/modules/logging_monitoring/) | [⚙️](config/logging_monitoring/config.yaml) | [📜](scripts/logging_monitoring/) | Structured logging, metrics collection, alerting |
| [`telemetry`](src/codomyrmex/telemetry/) | 32 | 20 | [📖](docs/modules/telemetry/) | [⚙️](config/telemetry/config.yaml) | [📜](scripts/telemetry/) | OpenTelemetry traces, spans, exporters |
| [`performance`](src/codomyrmex/performance/) | 20 | 5 | [📖](docs/modules/performance/) | [⚙️](config/performance/config.yaml) | [📜](scripts/performance/) | Benchmarking, profiling, performance visualization |
| [`maintenance`](src/codomyrmex/maintenance/) | 12 | 4 | [📖](docs/modules/maintenance/) | [⚙️](config/maintenance/config.yaml) | [📜](scripts/maintenance/) | Health checks, cleanup, system diagnostics |
| [`release`](src/codomyrmex/release/) | 8 | 5 | [📖](docs/modules/release/) | [⚙️](config/release/config.yaml) | [📜](scripts/release/) | Release management, changelog generation, versioning |

### 🧩 Framework & Utility Modules

| Module | Py | Tests | Docs | Config | Scripts | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| [`utils`](src/codomyrmex/utils/) | 20 | 17 | [📖](docs/modules/utils/) | [⚙️](config/utils/config.yaml) | [📜](scripts/utils/) | CLI helpers, string ops, file utils, decorators |
| [`validation`](src/codomyrmex/validation/) | 19 | 12 | [📖](docs/modules/validation/) | [⚙️](config/validation/config.yaml) | [📜](scripts/validation/) | Schema validation, data contracts, type checking |
| [`exceptions`](src/codomyrmex/exceptions/) | 13 | 7 | [📖](docs/modules/exceptions/) | [⚙️](config/exceptions/config.yaml) | [📜](scripts/exceptions/) | Comprehensive exception hierarchy (AI, IO, Git, Config) |
| [`events`](src/codomyrmex/events/) | 30 | 17 | [📖](docs/modules/events/) | [⚙️](config/events/config.yaml) | [📜](scripts/events/) | Event bus, pub/sub, event store, logging listeners |
| [`plugin_system`](src/codomyrmex/plugin_system/) | 14 | 10 | [📖](docs/modules/plugin_system/) | [⚙️](config/plugin_system/config.yaml) | [📜](scripts/plugin_system/) | Plugin discovery, lifecycle, dependency injection |
| [`dependency_injection`](src/codomyrmex/dependency_injection/) | 5 | 4 | [📖](docs/modules/dependency_injection/) | [⚙️](config/dependency_injection/config.yaml) | [📜](scripts/dependency_injection/) | IoC container, service locator, scoped lifetimes |
| [`concurrency`](src/codomyrmex/concurrency/) | 18 | 10 | [📖](docs/modules/concurrency/) | [⚙️](config/concurrency/config.yaml) | [📜](scripts/concurrency/) | Distributed locks, semaphores, Redis locking |
| [`compression`](src/codomyrmex/compression/) | 9 | 4 | [📖](docs/modules/compression/) | [⚙️](config/compression/config.yaml) | [📜](scripts/compression/) | gzip, zstd, brotli compression algorithms |
| [`templating`](src/codomyrmex/templating/) | 14 | 4 | [📖](docs/modules/templating/) | [⚙️](config/templating/config.yaml) | [📜](scripts/templating/) | Jinja2 templating, code generation templates |
| [`feature_flags`](src/codomyrmex/feature_flags/) | 9 | 6 | [📖](docs/modules/feature_flags/) | [⚙️](config/feature_flags/config.yaml) | [📜](scripts/feature_flags/) | Feature flag management, rollout strategies |
| [`tool_use`](src/codomyrmex/tool_use/) | 5 | 4 | [📖](docs/modules/tool_use/) | [⚙️](config/tool_use/config.yaml) | [📜](scripts/tool_use/) | Tool registration, execution, and discovery |
| [`testing`](src/codomyrmex/testing/) | 15 | 8 | [📖](docs/modules/testing/) | [⚙️](config/testing/config.yaml) | [📜](scripts/testing/) | Test fixtures, runners, coverage utilities |
| [`documentation`](src/codomyrmex/documentation/) | 56 | 27 | [📖](docs/modules/documentation/) | [⚙️](config/documentation/config.yaml) | [📜](scripts/documentation/) | Docusaurus site, docs generation, quality checks |
| [`docs_gen`](src/codomyrmex/docs_gen/) | 5 | 4 | [📖](docs/modules/docs_gen/) | [⚙️](config/docs_gen/config.yaml) | [📜](scripts/docs_gen/) | Automated documentation generation from source |
| [`module_template`](src/codomyrmex/module_template/) | 2 | 6 | [📖](docs/modules/module_template/) | [⚙️](config/module_template/config.yaml) | [📜](scripts/module_template/) | Canonical template for new module creation |
| [`operating_system`](src/codomyrmex/operating_system/) | 10 | 1 | [📖](docs/modules/operating_system/) | [⚙️](config/operating_system/config.yaml) | [📜](scripts/operating_system/) | OS interaction (macOS/Linux/Windows), filesystem |
| [`file_system`](src/codomyrmex/file_system/) | 3 | 3 | [📖](docs/modules/file_system/) | [⚙️](config/file_system/config.yaml) | [📜](scripts/file_system/) | File operations, directory walker, permissions |
| [`dark`](src/codomyrmex/dark/) | 5 | 4 | [📖](docs/modules/dark/) | [⚙️](config/dark/config.yaml) | [📜](scripts/dark/) | Dark PDF extraction and processing |
| [`demos`](src/codomyrmex/demos/) | 3 | 1 | [📖](docs/modules/demos/) | [⚙️](config/demos/config.yaml) | [📜](scripts/demos/) | Demo registry and showcase runner |
| [`formal_verification`](src/codomyrmex/formal_verification/) | 13 | 4 | [📖](docs/modules/formal_verification/) | [⚙️](config/formal_verification/config.yaml) | [📜](scripts/formal_verification/) | Z3 backend, SMT solver, invariant checking |
| [`system_discovery`](src/codomyrmex/system_discovery/) | 19 | 10 | [📖](docs/modules/system_discovery/) | [⚙️](config/system_discovery/config.yaml) | [📜](scripts/system_discovery/) | System introspection, capability detection |

### 🧬 ML Training & Optimization Modules

| Module | Py | Docs | Description |
|:---|:---:|:---:|:---|
| [`lora`](src/codomyrmex/lora/) | 3 | [📖](docs/modules/lora/) | LoRA fine-tuning adapters |
| [`peft`](src/codomyrmex/peft/) | 3 | [📖](docs/modules/peft/) | Parameter-efficient fine-tuning |
| [`rlhf`](src/codomyrmex/rlhf/) | 3 | [📖](docs/modules/rlhf/) | Reinforcement learning from human feedback |
| [`dpo`](src/codomyrmex/dpo/) | 3 | [📖](docs/modules/dpo/) | Direct preference optimization |
| [`distillation`](src/codomyrmex/distillation/) | 3 | [📖](docs/modules/distillation/) | Model distillation and compression |
| [`quantization`](src/codomyrmex/quantization/) | 6 | [📖](docs/modules/quantization/) | Model quantization (INT8, FP16) |
| [`distributed_training`](src/codomyrmex/distributed_training/) | 3 | [📖](docs/modules/distributed_training/) | Multi-GPU and distributed training |
| [`autograd`](src/codomyrmex/autograd/) | 4 | [📖](docs/modules/autograd/) | Automatic differentiation engine |
| [`matmul_kernel`](src/codomyrmex/matmul_kernel/) | 3 | [📖](docs/modules/matmul_kernel/) | Custom matrix multiplication kernels |
| [`softmax_opt`](src/codomyrmex/softmax_opt/) | 3 | [📖](docs/modules/softmax_opt/) | Softmax optimization (FlashAttention-style) |
| [`nas`](src/codomyrmex/nas/) | 3 | [📖](docs/modules/nas/) | Neural architecture search |
| [`model_merger`](src/codomyrmex/model_merger/) | 3 | [📖](docs/modules/model_merger/) | Model merging (TIES, SLERP, DARE) |
| [`slm`](src/codomyrmex/slm/) | 3 | [📖](docs/modules/slm/) | Small language model optimization |
| [`ssm`](src/codomyrmex/ssm/) | 3 | [📖](docs/modules/ssm/) | State space models (Mamba) |
| [`eval_harness`](src/codomyrmex/eval_harness/) | 3 | [📖](docs/modules/eval_harness/) | LLM evaluation harness |
| [`logit_processor`](src/codomyrmex/logit_processor/) | 3 | [📖](docs/modules/logit_processor/) | Logit manipulation and processing |
| [`tokenizer`](src/codomyrmex/tokenizer/) | 4 | [📖](docs/modules/tokenizer/) | Custom tokenizer training and management |

### 🔗 Data Pipeline & Infrastructure Modules

| Module | Py | Docs | Description |
|:---|:---:|:---:|:---|
| [`api`](src/codomyrmex/api/) | 47 | [📖](docs/modules/api/) | REST/GraphQL API framework |
| [`collaboration`](src/codomyrmex/collaboration/) | 32 | [📖](docs/modules/collaboration/) | Multi-agent collaboration protocols |
| [`ml_pipeline`](src/codomyrmex/ml_pipeline/) | 2 | [📖](docs/modules/ml_pipeline/) | ML pipeline orchestration |
| [`data_curation`](src/codomyrmex/data_curation/) | 3 | [📖](docs/modules/data_curation/) | Dataset curation and cleaning |
| [`synthetic_data`](src/codomyrmex/synthetic_data/) | 3 | [📖](docs/modules/synthetic_data/) | Synthetic data generation |
| [`text_to_sql`](src/codomyrmex/text_to_sql/) | 3 | [📖](docs/modules/text_to_sql/) | Natural language to SQL translation |
| [`semantic_router`](src/codomyrmex/semantic_router/) | 3 | [📖](docs/modules/semantic_router/) | Semantic intent routing |

### 🧩 Specialized Modules

| Module | Py | Docs | Description |
|:---|:---:|:---:|:---|
| [`ai_gateway`](src/codomyrmex/ai_gateway/) | 3 | [📖](docs/modules/ai_gateway/) | AI gateway and API proxy |
| [`aider`](src/codomyrmex/aider/) | 5 | [📖](docs/modules/aider/) | Aider AI coding assistant integration |
| [`neural`](src/codomyrmex/neural/) | 7 | [📖](docs/modules/neural/) | Neural network primitives |
| [`interpretability`](src/codomyrmex/interpretability/) | 3 | [📖](docs/modules/interpretability/) | Model interpretability and explainability |
| [`image`](src/codomyrmex/image/) | 2 | [📖](docs/modules/image/) | Image processing utilities |
| [`examples`](src/codomyrmex/examples/) | 13 | [📖](docs/modules/examples/) | Reference implementation examples |
| [`pai_pm`](src/codomyrmex/pai_pm/) | 7 | [📖](docs/modules/pai_pm/) | PAI Project Manager server (Bun/TypeScript) |
| [`soul`](src/codomyrmex/soul/) | 4 | [📖](docs/modules/soul/) | Biocognitive identity and persona engine |
| [`defense`](src/codomyrmex/defense/) | 4 | [📖](docs/modules/defense/) | Local active-defense: prompt-exploit detection, honeytokens, rate limiting |
| [`embodiment`](src/codomyrmex/embodiment/) | 11 | [📖](docs/modules/embodiment/) | Simulated sensors/actuators, WebSocket bridging, ROS-style pub/sub, 3D transforms |
| [`languages`](src/codomyrmex/languages/) | 31 | [📖](docs/modules/languages/) | Language runtime adapters (Python, JS/TS, Go, Java, Rust, Ruby, Swift, R, PHP, Elixir, C++, C#) |
| [`manuscript`](src/codomyrmex/manuscript/) | 24 | [📖](docs/modules/manuscript/) | Manuscript token computation and publication figure generation |
| [`vision`](src/codomyrmex/vision/) | 5 | [📖](docs/modules/vision/) | Visual document processing: annotation extraction, PDF extraction, VLM client |

---

## 🔬 Module Dependency Architecture

```mermaid
graph LR
    subgraph Foundation["Foundation Layer"]
        Utils["utils"]
        Exceptions["exceptions"]
        Events["events"]
        Validation["validation"]
        Config["config_management"]
    end

    subgraph DataLayer["Data Layer"]
        DB["database_management"]
        Cache["cache"]
        Serial["serialization"]
        Docs["documents"]
        Memory["agentic_memory"]
    end

    subgraph AILayer["AI Layer"]
        LLM["llm"]
        Agents["agents"]
        Cerebrum["cerebrum"]
        RAG["graph_rag"]
        VS["vector_store"]
        PE["prompt_engineering"]
    end

    subgraph InfraLayer["Infrastructure Layer"]
        Cloud["cloud"]
        Container["containerization"]
        Deploy["deployment"]
        CICD["ci_cd_automation"]
        Net["networking"]
    end

    subgraph SecurityLayer["Security Layer"]
        Auth["auth"]
        Crypto["crypto"]
        Encrypt["encryption"]
        Identity["identity"]
        Privacy["privacy"]
    end

    subgraph AppLayer["Application Layer"]
        Orch["orchestrator"]
        MCP["model_context_protocol"]
        CLI["cli"]
        Website["website"]
        PAI["email + calendar"]
    end

    Foundation --> DataLayer
    Foundation --> SecurityLayer
    DataLayer --> AILayer
    SecurityLayer --> AILayer
    AILayer --> AppLayer
    InfraLayer --> AppLayer
    DataLayer --> InfraLayer
```

---

## 🚀 Agent Orchestration Pipeline

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Orchestrator
    participant MCP as MCP Server
    participant Agents
    participant LLM as LLM Provider
    participant Tools

    User->>CLI: codomyrmex run --task "analyze codebase"
    CLI->>Orchestrator: Create workflow
    Orchestrator->>MCP: Register available tools
    MCP->>Tools: Discover 622 runtime tools (complete dependency profile; 632 source decorators; 132 top-level modules)
    Orchestrator->>Agents: Dispatch agent
    Agents->>LLM: Generate completion (Gemini 2.5 Pro)
    LLM-->>Agents: Response + tool calls
    Agents->>MCP: Execute tool calls
    MCP->>Tools: Run git_analysis, static_analysis, etc.
    Tools-->>MCP: Results
    MCP-->>Agents: Tool outputs
    Agents-->>Orchestrator: Completed task
    Orchestrator-->>CLI: Display results
    CLI-->>User: Formatted output
```

---

## 🏗️ Project Structure

```text
codomyrmex/
├── .github/                  # 37 GitHub Actions workflows, templates, docs
├── config/                   # 100 top-level config dirs, 94 config.yaml files
├── docs/                     # 1,258 Markdown files (see inventory); 21 top-level sections
│   ├── ARCHITECTURE.md       # System architecture
│   ├── AGENTS.md             # Agent coordination
│   ├── SPEC.md               # Technical specification
│   ├── PAI.md                # Personal AI reference
│   ├── PAI_DASHBOARD.md      # PAI dashboard reference
│   ├── index.md              # MkDocs site index
│   ├── getting-started/      # 21 quick-start docs
│   ├── development/          # 11 dev guides
│   ├── modules/              # Per-module doc directories (see inventory for counts)
│   ├── security/             # 11 security guides
│   ├── agi/                  # 14 AGI theory docs
│   └── ... (16 directories)
├── scripts/                  # 445+ orchestrator scripts
│   ├── agents/               # Jules batch dispatch, harvester
│   ├── maintenance/          # Config generation, health checks
│   └── ... (90+ module scripts)
├── projects/                 # Project workspaces (test_project/, a nested Git worktree)
├── src/codomyrmex/           # Main source (132 modules)
│   ├── agents/               # 285 files
│   ├── llm/                  # 65 files
│   ├── security/             # 51 files
│   └── ... (127 more modules)
├── CHANGELOG.md              # Release history
├── CITATION.cff              # Citation metadata
└── pyproject.toml            # uv-managed project config (uv_build backend)
```

---

## 📊 Aggregate Statistics

| Metric | Value |
|:---|:---:|
| **Total Modules** | 132 (top-level under `src/codomyrmex/`) |
| **Total Python Files** | 3,000+ |
| **Collected tests** | 37,469 in the complete locked dependency profile (`uv run --locked --all-extras --group docs python scripts/doc_inventory.py --pytest`) |
| **Documentation Files** | 1,258 Markdown under `docs/` (`find docs -name '*.md'`) |
| **GitHub Workflows** | 37 (`.github/workflows/*.yml`) |
| **MCP Runtime Tools** | 622 (generated runtime manifest in the complete locked dependency profile) |
| **MCP Tool Decorators** | 632 (`@mcp_tool` lines, production tree) |
| **`mcp_tools.py` files** | 154 (non-test) |
| **PAI Skills** | 81 installed |
| **RASP Gap Report** | `uv run python scripts/rasp_gap_report.py` |
| **Ruff / ty** | Run locally; targets in `pyproject.toml` |
| **Testing Policy** | Zero-Mock for active suites; scope and exclusions are reported by each gate |
| **Coverage Gate** | **60%** (`fail_under` in `pyproject.toml`; CI + `make test` use `--cov-fail-under=60`; plain `uv run pytest` skips `--cov`; `meme/` omitted from coverage run) |
| **Default LLM** | Gemini 2.5 Pro |
| **Package Manager** | uv |
| **Python Version** | 3.11 – 3.14 |

---

## 🔌 LLM Provider Matrix

| Provider | Model | Status | Free Tier | Streaming | Tool Use |
|:---|:---|:---:|:---:|:---:|:---:|
| **Google Gemini** | gemini-2.5-pro | ✅ | ✅ | ✅ | ✅ |
| **Google Imagen** | imagen-3.0-generate-002 | ✅ | ❌ | — | — |
| **Google Veo** | veo-2.0-generate-001 | ✅ | ❌ | — | — |
| **OpenRouter** | Llama 3.3 70B | ✅ | ✅ | ✅ | ✅ |
| **OpenRouter** | DeepSeek R1 | ✅ | ✅ | ✅ | ✅ |
| **OpenRouter** | Google Gemma 3 | ✅ | ✅ | ✅ | ✅ |
| **Anthropic** | Claude 3.5 Sonnet | ✅ | ❌ | ✅ | ✅ |
| **OpenAI** | GPT-4o | ✅ | ❌ | ✅ | ✅ |
| **OpenAI** | o1 / o3-mini | ✅ | ❌ | ✅ | ✅ |
| **Perplexity** | sonar-pro | ✅ | ❌ | ✅ | — |
| **Ollama** | any local model | ✅ | ✅ | ✅ | ✅ |
| **Claude 3.7** | claude-3-7-sonnet | ✅ | ❌ | ✅ | ✅ |

---

## 🤖 Agent Dispatch Architecture

```mermaid
graph TD
    subgraph Dispatch["Agent Dispatch Layer"]
        Jules["Jules CLI v0.1.42"]
        GeminiCLI["Gemini CLI v0.22.5"]
        Claude["Claude Code"]
        Codex["Codex CLI"]
    end

    subgraph Orchestration["Orchestration"]
        BatchDispatch["jules_batch_dispatch.sh"]
        MegaSwarm["mega_swarm_dispatcher.py"]
        Harvester["mega_swarm_harvester.py"]
    end

    subgraph Targets["Target Modules - 132"]
        M1["agentic_memory"]
        M2["agents"]
        Mdots["..."]
        M95["website"]
    end

    MegaSwarm --> Jules
    BatchDispatch --> Jules
    Jules --> Targets
    GeminiCLI --> Targets
    Claude --> Targets
    Harvester --> Jules
    Harvester -->|"Pull and Apply"| Targets
```

---

## 🧪 Testing Philosophy

> See [docs/development/testing-strategy.md](docs/development/testing-strategy.md) for the full guide.

```mermaid
graph LR
    subgraph Policy["Zero-Mock Policy"]
        direction TB
        R1["Real methods only"]
        R2["Real file I/O"]
        R3["Real network calls"]
        R5["No unittest.mock"]
        R6["No MagicMock"]
    end

    subgraph Layers["Test Layers"]
        Unit["Unit Tests - 800+ files"]
        Integration["Integration Tests"]
        E2E["End-to-End Validation"]
    end

    Policy --> Layers
```

```bash
# Run all tests (no coverage by default)
uv run pytest tests/ -v --tb=short

# Same suite with 60% coverage gate
make test

# Run a specific module
uv run pytest tests/unit/llm/ -v

# Lint and format
uv run ruff check .          # lint
uv run ruff format .         # format
uv run ty check --output-format concise src/ scripts/ tests/  # type check
```

---

## 🗺️ Configuration Architecture

> See [config/](config/) for 100 top-level configuration directories and 94 live `config.yaml` files.

```mermaid
graph TB
    subgraph ConfigRoot["config/"]
        C1["agents/config.yaml"]
        C2["llm/config.yaml"]
        C3["security/config.yaml"]
        Cdots["... 94 config.yaml files"]
    end

    subgraph Scripts["scripts/"]
        S1["agents/orchestrator.py"]
        S2["llm/demo.py"]
        S3["security/audit.py"]
        Sdots["... 445+ scripts"]
    end

    subgraph Source["src/codomyrmex/"]
        Src1["agents/"]
        Src2["llm/"]
        Src3["security/"]
        SrcDots["..."]
    end

    C1 -.->|"YAML load"| S1
    C2 -.->|"YAML load"| S2
    C3 -.->|"YAML load"| S3
    S1 -->|"import"| Src1
    S2 -->|"import"| Src2
    S3 -->|"import"| Src3
```

---

## 🏠 Personal AI Dashboard

From the repository root, start Codomyrmex Admin:

```bash
uv run python scripts/website/launch_dashboard.py
```

Open the URL printed by the launcher (default: `http://127.0.0.1:8787/`). Use Admin to browse the agent catalog, MCP tools, and the PAI skills inventory under **Awareness**. Agent execution is separate, under **Dispatch**.

For project management, `uv run python scripts/pai/dashboard.py` also starts the optional Bun-based PAI Project Manager on port `8888` when Bun is available. Neither launcher opens a browser by default; `--open` opens only Admin once it is ready. Port `3000` is for Docusaurus, not either dashboard. If Admin's default port is busy, run its launcher with `--port 0` and use the new URL it prints.

See the [dashboard setup guide](docs/pai/dashboard-setup.md) for navigation and troubleshooting.

---

## ⚡ Quick Start

The Python package uses **UTC calendar versions** (`YYYY.M.N`) starting at
`2026.12.0`. Review [migration advice](docs/reference/migration-guide.md) before
changing a `1.x` constraint. The technical report has a separate version.

Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and Python 3.11.5 or later, then run:

```bash
git clone https://github.com/docxology/codomyrmex.git
cd codomyrmex
uv sync --locked --no-default-groups
uv run --no-sync codomyrmex --version
```

This verifies that the package is installed in the local environment. The [setup guide](docs/getting-started/setup.md) covers feature-specific dependencies and configuration. For a bounded example, follow the [local dependency-ordering check](docs/verification/README.md). The [testing guide](docs/development/testing-strategy.md) describes how to select a test scope.

**Containers.** Run `make docker-build` and `make docker-run` to serve Admin
at `http://127.0.0.1:8000/`. The [Dockerfile](Dockerfile) retains the CLI as
the default entry point. For both dashboards, run
`docker compose up --build app dashboard` with [Compose](docker-compose.yml).
Admin listens on host port 8787 and the Bun Project Manager on 8888. Both
ports are published on loopback for local use. Use `docker compose down`
to stop the stack. The Project Manager keeps projects, missions and tasks in
the `pm-state` volume mounted at `/home/bun/.claude/MEMORY/STATE`. Start the
same Compose project again to reuse the records. `docker compose down --volumes`
deletes the stack's named volumes, including these records.

**Static site entry:** [index.html](index.html) at the repo root redirects to `/output/website/index.html` once the website build has populated `output/website/`. **Bun** lockfiles belong next to Bun `package.json` files (for example `src/codomyrmex/pai_pm/server/`); the repository root uses npm via [package.json](package.json).

---

## 📋 Documentation Standards

Every module follows the **RASP** documentation pattern:

| Document | Purpose | Links |
|:---|:---|:---|
| `README.md` | Human-readable overview | [Root README](README.md), [Docs README](docs/README.md) |
| `AGENTS.md` | Agent-readable instructions | [Root AGENTS](AGENTS.md), [Docs AGENTS](docs/AGENTS.md) |
| `SPEC.md` | Technical specification | [Root SPEC](SPEC.md), [Docs SPEC](docs/SPEC.md) |
| `PAI.md` | Personal AI integration | [Root PAI](PAI.md), [Docs PAI](docs/PAI.md) |

---

## 🏗️ `.github/` Directory Overview

> This directory powers the GitHub-hosted infrastructure for Codomyrmex.

### Workflows (37 total)

| Category | Workflows | Description |
|:---|:---|:---|
| **Core CI/CD** | [ci.yml](.github/workflows/ci.yml), [security.yml](.github/workflows/security.yml), [release.yml](.github/workflows/release.yml), [pre-commit.yml](.github/workflows/pre-commit.yml) | Lint, test, security scan, release |
| **Code Quality** | [code-health.yml](.github/workflows/code-health.yml), [benchmarks.yml](.github/workflows/benchmarks.yml), [documentation.yml](.github/workflows/documentation.yml), [documentation-validation.yml](.github/workflows/documentation-validation.yml) | Quality gates, benchmarks, docs |
| **PR Automation** | [auto-merge.yml](.github/workflows/auto-merge.yml), [pr-labeler.yml](.github/workflows/pr-labeler.yml), [pr-title-check.yml](.github/workflows/pr-title-check.yml), [pr-conflict-check.yml](.github/workflows/pr-conflict-check.yml), [pr-coverage-comment.yml](.github/workflows/pr-coverage-comment.yml), [pr-linter-comments.yml](.github/workflows/pr-linter-comments.yml) | Auto-merge, labeling, coverage |
| **AI Dispatch** | [gemini-dispatch.yml](.github/workflows/gemini-dispatch.yml), [gemini-invoke.yml](.github/workflows/gemini-invoke.yml), [gemini-review.yml](.github/workflows/gemini-review.yml), [gemini-triage.yml](.github/workflows/gemini-triage.yml), [gemini-scheduled-triage.yml](.github/workflows/gemini-scheduled-triage.yml), [jules-dispatch.yml](.github/workflows/jules-dispatch.yml) | Gemini and Jules agent orchestration |
| **Maintenance** | [maintenance.yml](.github/workflows/maintenance.yml), [cleanup-branches.yml](.github/workflows/cleanup-branches.yml), [lock-threads.yml](.github/workflows/lock-threads.yml), [workflow-coordinator.yml](.github/workflows/workflow-coordinator.yml), [workflow-status.yml](.github/workflows/workflow-status.yml) | Repo health, branch cleanup, status |
| **Community** | [first-interaction.yml](.github/workflows/first-interaction.yml), [first-pr-merged.yml](.github/workflows/first-pr-merged.yml), [agent-welcome.yml](.github/workflows/agent-welcome.yml), [agent-metrics.yml](.github/workflows/agent-metrics.yml) | Onboarding, agent welcome |
| **Dependencies** | [dependency-review.yml](.github/workflows/dependency-review.yml), [sbom.yml](.github/workflows/sbom.yml) | Dep review, SBOM generation |

### Community & Configuration Files

| File | Purpose |
|:---|:---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributor guide with PR process and code standards |
| [CODEOWNERS](.github/CODEOWNERS) | Auto-assignment of reviewers by file path |
| [PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md) | Standard PR checklist |
| [ISSUE_TEMPLATE/](.github/ISSUE_TEMPLATE/) | Bug reports, feature requests, Jules tasks, docs issues |
| [dependabot.yml](.github/dependabot.yml) | Automated dependency update configuration |
| [release-drafter.yml](.github/release-drafter.yml) | Auto-generated release notes |
| [FUNDING.yml](.github/FUNDING.yml) | GitHub Sponsors configuration |
| [WORKFLOW_IMPROVEMENTS.md](.github/WORKFLOW_IMPROVEMENTS.md) | Planned workflow enhancements |
| [WORKFLOW_TESTING_GUIDE.md](.github/WORKFLOW_TESTING_GUIDE.md) | Guide for testing GitHub Actions locally |

---

## 🤝 Contributing

We welcome contributions! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for standards, the Zero-Mock testing policy, PR workflow, and coding guidelines.

**Key requirements:**

- All tests must use real implementations (Zero-Mock policy — no `unittest.mock` or `MagicMock`)
- Coverage must not drop below the **60%** gate in `pyproject.toml` (`[tool.coverage.report]` and pytest `addopts`)
- All new modules need `README.md`, `AGENTS.md`, `SPEC.md`, and `PAI.md` (RASP pattern)
- Run `uv run ruff check .` and `uv run ty check --output-format concise src/ scripts/ tests/` before submitting

---

## 📜 License

MIT License — see [LICENSE](LICENSE) for details.

Copyright © 2025–2026 The Codomyrmex Contributors ([@docxology](https://github.com/docxology))

---

<p align="center">
  <b>Built with 🐜 Codomyrmex — A Modular Software Colony</b><br>
  <sub>132 modules · 622 runtime MCP tools · 632 decorators · 1,258 docs · 37 workflows · Zero-Mock policy · Evidence-scoped</sub>
</p>

<!-- Keywords for discoverability: AI agent framework, MCP tools, Model Context Protocol, autonomous software engineering, multi-agent orchestration, LLM tooling, Python AI library, agentic coding, Claude tools, Gemini tools, GPT tools, vector store, graph RAG, code analysis, static analysis, security scanning, personal AI infrastructure, PAI -->

## Navigation

- **Self**: `README.md`
- **Agents**: [AGENTS.md](AGENTS.md)
- **Spec**: [SPEC.md](SPEC.md)
