# Ripple architecture

User inputs are one environment, an editable profile and an explicit run request.

```mermaid
flowchart TD
  UI[React + Vite + TypeScript + Zustand] -->|REST| API[FastAPI + Pydantic]
  API --> Runner[asyncio orchestrator]
  Runner -->|WebSocket events| UI
  Runner --> Branches[Four original goals and optional side paths]
  Branches -->|HTTPX| Reactor[FastPAN2]
  Reactor --> Validate[FFprobe and FFmpeg]
  Validate --> Hydrogen[Gemini Hydrogen]
  Hydrogen -->|decision| Branches
  Branches --> Store[SQLite and local media]
  Store --> Neon[Neon evidence synthesis]
  Neon --> UI
  Neon --> Layout[Nano Banana room edit and Gemini verification]
  Layout --> UI
```

Keep one immutable environment snapshot and profile per run. Original goals start there. A child inherits the parent history through a single recorded observation and starts from its latest safe checkpoint or the original room. Later child steps use their own frames with the inherited checkpoint as fallback. Aggregate evidence across branches without merging physical states. Inspect geometry, identity, crutch count and prompt rewriting before trusting apparent difficulties. Generated interactions are exploratory hypotheses. They cannot quantify real injury risk or guarantee safety.

The scheduler starts at up to two active jobs and adapts toward the configured limit. Creation is paced independently. Every submission attempt is recorded before sending. Ambiguous acceptance blocks a new submission. Resume polls known IDs. Depth and retries are configurable. A zero total means no fixed global cap.

See [agent design](agent-design.md), [storage](storage.md) and [contracts](api-integration.md). Phase 1 used a different inhabited room and proposed JSON-only metadata. The empty supplied scene and SQLite supersede those assumptions.
