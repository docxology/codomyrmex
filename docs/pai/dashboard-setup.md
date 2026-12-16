# Dashboard Setup Guide

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: March 2026

**Codomyrmex Admin** is the Python dashboard for modules, agents, tools, and PAI status. The optional **PAI Project Manager** is a separate Bun app for missions, projects, and tasks. Port `3000` is the default for Docusaurus, not either dashboard.

## Codomyrmex Admin Dashboard (port 8787)

From the repository root, run:

```bash
uv run python scripts/website/launch_dashboard.py
```

Use the URL printed by the launcher (default: `http://127.0.0.1:8787/`). The root redirects to `/output/website/index.html`. The launcher does not open a browser by default; add `--open` to open Admin after it is ready.

If a tab at port `3000` is blank, return to the URL printed by the Admin launcher rather than reloading the docs port. If port `8787` is busy, choose a free Admin port without stopping the other service:

```bash
uv run python scripts/website/launch_dashboard.py --port 0
```

Use the new URL it prints. If the page still does not load, check the launcher's generation and startup messages and leave it running while you browse. Admin has no built-in authentication; keep the default loopback bind for local use. The `--host` and `--port` flags control the bind address and port.

### Admin pages

Use the navigation bar or keyboard page finder. Page paths are on the Admin server; `/api/...` paths serve JSON rather than dashboard HTML.

| Page | Path | Purpose |
|------|------|---------|
| **Dashboard** | `/output/website/index.html` | System and module overview |
| **Health**, **Pipelines**, **Telemetry** | `/output/website/health.html`, `/output/website/pipelines.html`, `/output/website/telemetry.html` | Operational status |
| **Modules** | `/output/website/modules.html` | Module inventory and status |
| **Agents** | `/output/website/agents.html` | Browse available agent integrations; separate from execution |
| **Dispatch** | `/output/website/dispatch.html` | Start or stop an agent conversation and monitor its status |
| **Tools** | `/output/website/tools.html` | Browse MCP tools and read-only or elevated classifications from the trust policy; a label does not grant approval |
| **Awareness** | `/output/website/awareness.html` | PAI status; open `/output/website/awareness.html#skills` for the PAI skill inventory |
| **Control** | `/output/website/pai_control.html` | PAI bridge status and workflow controls |
| **Scripts**, **Config**, **Docs** | `/output/website/scripts.html`, `/output/website/config.html`, `/output/website/docs.html` | Run scripts, manage config, and browse documentation |
| **Chat** | `/output/website/chat.html` | Optional chat through a running Ollama service |

---

## PAI Project Manager Dashboard (port 8888)

A TypeScript/Bun dashboard for managing PAI missions, projects, and tasks. The modular server lives in `src/codomyrmex/agents/pai/pm/` with route handlers split into separate files under `routes/`.

### Starting

Install the optional PM dependencies once by running `bun install --frozen-lockfile`
in `src/codomyrmex/agents/pai/pm`. The launcher does not install packages.
From the repository root, run the combined launcher:

```bash
uv run python scripts/pai/dashboard.py
```

It starts Admin and attempts to start the Project Manager. The PM URL is printed only after both its health endpoint and its dashboard page respond (default: `http://127.0.0.1:8888/`). The combined launcher does not open a browser by default; `--no-open` still works, and `--open` opens only Admin after it is ready.

If Bun is missing or PM fails to start, the launcher explains the problem and continues with Admin only. Install Bun or check its startup errors before retrying; if the PM port is busy, use `--pm-port <free-port>`. To intentionally run only Admin, use the standalone launcher above or pass `--no-pai-pm`.

To replace a running dashboard, press Ctrl+C in its original terminal and run the launcher again. With `--restart`, the combined launcher only stops listeners it can verify as dashboards from this checkout running as your user. Automatic stopping requires `lsof` and Linux process handles (pidfds). If verification is unavailable or a listener is unrelated, it is left alone; stop your own dashboard manually or choose another port (`--port 0` for Admin or `--pm-port <free-port>` for PM).

### 15 Interface Tabs

| Tab | Purpose |
|-----|---------|
| **Analytics** | Mission/project/task KPIs, status/priority charts, completion bars |
| **Awareness** | PAI awareness data — mission/project context and system state |
| **Blockers** | Blocked items and dependency tracking |
| **Board** | Kanban: ACTIVE, PLANNING, IN PROGRESS, BLOCKED, PAUSED, COMPLETED |
| **Calendar** | Google Calendar integration, event creation, attendee management |
| **Email** | AgentMail + Gmail dual-provider, AI-assisted compose (ollama/gemini/claude) |
| **Data** | Mission, project, and task tables with filters and status badges |
| **Dispatch** | Algorithm phase execution (Summarize, Scope & Plan, Review, Enact) |
| **Git** | Repository sync, branch management, push/pull/unlink per project |
| **Integration** | GitHub bridge, PR/issue tracking, JSON/CSV data export |
| **Interview** | Task specification interviews for requirement gathering |
| **Network** | Force-directed mission→project→task graph visualization |
| **Projects** | Per-project drill-down with task breakdown |
| **Timeline** | Temporal project view with Gantt-style visualization |
| **🚴 Bike Ride** | LLM-powered email briefing — unanswered Gmail threads, A/B/C drafts, TTS |

### Modular Server Architecture

```
src/codomyrmex/agents/pai/pm/
├── server.ts           # Bun HTTP server entry point
├── config.ts           # Port, paths, environment
├── helpers.ts          # Utility functions (JSON, CORS, parsing)
├── PMDashboard.ts      # Dashboard HTML generator (fallback)
├── spa/
│   └── index.html      # Full 15-tab SPA (served as static file)
├── routes/
│   ├── missions.ts     # /api/missions CRUD
│   ├── projects.ts     # /api/projects CRUD
│   ├── tasks.ts        # /api/tasks CRUD
│   ├── github.ts       # /api/github/* sync
│   ├── dispatch.ts     # /api/dispatch/*
│   ├── interview.ts    # /api/interview/*
│   ├── awareness.ts    # /api/awareness
│   ├── calendar.ts     # /api/calendar/* (Google Calendar OAuth)
│   └── email.ts        # /api/email/*, /api/bikeride/*
└── services/
    └── oauth.ts        # Gmail/Calendar OAuth helpers
```

### Selected PM API endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/health` | GET | Server health check |
| `/api/awareness` | GET | PAI awareness data |
| `/api/missions`, `/api/projects`, `/api/tasks` | GET/POST | List or create records |
| `/api/missions/{id}`, `/api/projects/{id}` | GET/PUT/DELETE | Read, update, or delete a record |
| `/api/tasks/{project}/{task}` | PUT | Update a task |
| `/api/github/sync` | POST | GitHub repository sync |
| `/api/dispatch/execute` | POST | Algorithm phase execution |
| `/api/interview/start` | POST | Task specification interview |
| `/api/calendar/` routes | Varies | Google Calendar integration |
| `/api/email/compose` | POST | LLM-powered email drafting |
| `/api/bikeride/load` | POST | Load unanswered Gmail threads and generate drafts |
| `/api/bikeride/send` | POST | Send a selected draft reply |
| `/api/bikeride/tts` | POST | Text-to-speech for email briefings |
| `/api/bikeride/improve` | POST | Revise a draft for grammar and clarity |

### LLM Configuration

Optional LLM features, such as email drafting, require a configured backend.

| Variable | Default | Purpose |
|----------|---------|--------|
| `PAI_PM_LLM_BACKEND` | `ollama` | Backend: `ollama`, `gemini`, or `claude` |
| `PAI_PM_LLM_MODEL` | `gemma3:4b` | Model name |
| `PAI_PM_LLM_TIMEOUT` | `60000` | Subprocess timeout (ms) |

---

## Viewing PAI state in Admin

Use **Awareness** to inspect available PAI mission, project, task, and skill data without starting the Project Manager. If a local PAI installation or data is unavailable, Admin can still be used for repository views such as Modules and Tools.

---

## Signposting

- **Self**: [dashboard-setup.md](dashboard-setup.md)
- **Architecture**: [architecture.md](architecture.md)
- **Tool Reference**: [tools-reference.md](tools-reference.md)
- **On Ramp**: [on-ramp.md](on-ramp.md)
- **Root Bridge**: [../../PAI.md](../../PAI.md)
