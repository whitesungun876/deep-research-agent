# Budget-Aware Deep Research Agent

An opinionated **deep research agent** that answers complex questions under **strict budget constraints**.  
Instead of blindly calling tools, it plans, reuses memory, and explains **what it could not cover** due to limits such as:

- `max_context_tokens` (e.g. 2,000)
- `max_tool_calls` (e.g. 8)
- `max_cost_usd` (e.g. $0.05 per session)
- `max_exploration_rounds` (per-entity exploration cap; see [`evaluation.md`](evaluation.md))

This project is built to satisfy **G3-style** assignment expectations:

- Handles multi-part research questions
- Implements a clear memory strategy under constraints
- Uses a budget-aware tool-use policy
- Documents architectural trade-offs in [`evaluation.md`](evaluation.md)

**Pipeline (backend):** Planner → Retrieval → evidence-first Memory → Constraint decisions → Synthesizer (template-based; no LLM in the core synthesis path).

---

## 1. High-level architecture

The system splits into two parts:

- **Backend (FastAPI, this repo)**  
  - Single base URL; OpenAPI for Dify import: [`integrations/dify/openapi.yaml`](integrations/dify/openapi.yaml) (set `servers.url` to your public API base)  
  - Research pipeline, SQLite memory, retrieval (web search + optional fetch)

- **Agent orchestration (Dify)**  
  - Runs the **Budget-Aware Deep Research Agent** in chat  
  - Calls the backend via the OpenAPI tool  
  - Uses the system prompt in [`integrations/dify/agent_system_prompt.txt`](integrations/dify/agent_system_prompt.txt) for routing, budgeting guidance, and answer shape

### Backend API (OpenAPI 3.1)

Key operations (see OpenAPI for full schemas):

| Method & path | `operationId` | Role |
|---------------|-----------------|------|
| `GET /health` | `health_check` | Returns `{"status":"ok"}` when ready |
| `POST /research` | `deep_research` | End-to-end research run |
| `GET /research/runs/{run_id}` | `get_research_run` | Poll or fetch a prior run |
| `POST /memory/query` | `memory_query` | Query structured memory (`evidence`, `synthesis`) |
| `POST /memory/evidence` | `memory_ingest_evidence` | Ingest one evidence row |

**`POST /research` input**

- `query`: user question  
- `budget` (optional): `max_context_tokens`, `max_tool_calls`, `max_cost_usd`, `max_exploration_rounds`, plus `compression_trigger_tokens` / `fallback_model_trigger_usd` (see [`app/schemas.py`](app/schemas.py))

**`POST /research` output (high level)**

- `run_id`, `answer`, `evidence_used`, `comparative_analysis`, `forecast`  
- `uncertainty_and_conflicts`, `omitted_due_to_constraints`  
- `plan`, `constraints` (includes e.g. `tokens_used`, `token_limit`, tool/cost state)

**`max_context_tokens` in this service** is the **cumulative tiktoken estimate** for one research session over search/fetch text—not the Dify model’s single-turn context. Details: [`evaluation.md`](evaluation.md) §5.

Internally, memory lives in **SQLite** ([`app/db/schema.sql`](app/db/schema.sql)) with **structured tables** (`evidence`, `synthesis`, `research_runs`) and **keyword/metadata** retrieval—not a vector DB. That is intentional under the budget constraints (see [`evaluation.md`](evaluation.md)).

---

## 2. Budget-aware agent behavior (Dify)

The Dify agent should follow the **system prompt** in [`integrations/dify/agent_system_prompt.txt`](integrations/dify/agent_system_prompt.txt), which covers:

- **Tool routing**  
  - `deep_research` for complex, multi-part, or predictive questions  
  - `memory_query` first when reusing known entities/topics  
  - `get_research_run` for follow-ups on runs  
  - `memory_ingest_evidence` for durable, reusable claims  

- **Budget awareness**  
  - Sensible defaults aligned with the backend (`max_context_tokens` ≈ 2000, `max_tool_calls` ≈ 8, `max_cost_usd` ≈ 0.05)  
  - Respect explicit user budgets  
  - Avoid unnecessary heavy tool calls  
  - When most of the question is covered, prefer stating **what remains unexplored** over endless exploration  

- **Answer structure**  
  - Direct answer, key comparisons / findings, evidence basis (`memory_query` vs `deep_research`)  
  - Uncertainties / conflicts, predictions or trends if asked  
  - Explicit omissions due to budget or memory limits  

- **Failure & reflection**  
  - On limits or noisy retrieval: explain what went wrong, add a **“Budget-aware strategy / What I would change next time”** section, and suggest rescoping or splitting the question  

---

## 3. Memory & retrieval design

- **Structured SQLite memory**  
  - Tables `evidence` and `synthesis` (plus `research_runs` for run records)—not generic chat logs  
  - Fields include `entity`, `topic`, `claim`, `evidence_span`, `source_url`, `confidence`, timestamps; synthesis rows reference evidence via `derived_from_json`  

- **Retrieval**  
  - `memory_query` uses SQL `LIKE` + optional `entity` / `topic` filters (see [`app/memory.py`](app/memory.py))  
  - Web retrieval uses search + optional page fetch with retries/fallback (see [`app/retrieval.py`](app/retrieval.py))  

- **Orchestration-side state**  
  - Dify holds conversation; this backend persists **evidence, synthesis, and run results** for reuse and auditing  

This favors **transparency and predictable cost** over maximal semantic recall; trade-offs are documented in [`evaluation.md`](evaluation.md).

---

## 4. How to run

### 4.1 Docker (recommended)

Install [Docker Desktop](https://docs.docker.com/desktop/install/mac-install/) (or your platform equivalent) and start it. See [Docker Desktop docs](https://docs.docker.com/desktop/) for troubleshooting.

```bash
cd "/path/to/deep research agent"   # your actual path
docker compose up --build -d
```

Optional env vars: `cp .env.example .env`, edit, uncomment `env_file` in [`docker-compose.yml`](docker-compose.yml), then `docker compose up -d` again.

- API: <http://127.0.0.1:8000> — `/health`, `/docs`  
- DB: `./data/memory.sqlite3`  

Stop and keep data: `docker compose down`

### 4.2 Local Python

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # optional
uvicorn app.main:app --reload --port 8000
```

OpenAPI JSON: `http://localhost:8000/openapi.json`

**Example `curl`**

```bash
curl -s http://localhost:8000/research \
  -H 'content-type: application/json' \
  -d '{
    "query":"Compare OpenAI, Anthropic, and Google on agent strategy and outline likely trends for the next year",
    "budget":{"max_context_tokens":2000,"max_tool_calls":8,"max_cost_usd":0.05}
  }' | jq
```

### 4.3 Dify agent

1. Expose the API on a URL Dify can reach (tunnel or deploy); see [`integrations/dify/README.md`](integrations/dify/README.md).  
2. **Custom tool → OpenAPI**: import [`integrations/dify/openapi.yaml`](integrations/dify/openapi.yaml) and set `servers.url`.  
3. Create an **Agent** app and paste [`integrations/dify/agent_system_prompt.txt`](integrations/dify/agent_system_prompt.txt) as the system prompt.  
4. Enable tools: `health_check`, `deep_research`, `get_research_run`, `memory_query`, `memory_ingest_evidence`.  

Optional code-node sample: [`integrations/dify_code_node_example.py`](integrations/dify_code_node_example.py).

**Debug screenshots (optional):** [`docs/screenshots/`](docs/screenshots/)

---

## 5. Example queries

Questions that stress budgeting and memory behavior:

- **Memory & budget trade-offs**  
  > Within at most 2,000 context tokens and 8 tool calls, how would you design memory and retrieval for a deep research agent over a single company’s internal policy corpus?

- **Multi-vendor comparison**  
  > Compare OpenAI, Anthropic, and Google on agent platforms and workflows (2024–2025). Focus on tooling/APIs, memory handling, and enterprise readiness, and state what you cannot cover within budget.

- **Broad, open-ended**  
  > Give a budget-aware overview of real-world enterprise use cases and failure modes for agentic LLM systems, and how you would adjust research strategy on a follow-up run.

---

## 6. Files of interest

| Path | Purpose |
|------|---------|
| [`app/`](app/) | FastAPI app, agent, memory, retrieval, constraints |
| [`integrations/dify/openapi.yaml`](integrations/dify/openapi.yaml) | OpenAPI spec for Dify |
| [`integrations/dify/agent_system_prompt.txt`](integrations/dify/agent_system_prompt.txt) | Dify system prompt |
| [`integrations/dify/README.md`](integrations/dify/README.md) | Short Dify setup checklist |
| [`evaluation.md`](evaluation.md) | Trade-offs and evaluation under budgets |
| [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml) | Container run |
| [`static/`](static/) | Browser demo page |

---

## 7. Evaluation criteria (G3 alignment)

- **Task decomposition** — Planner breaks multi-part questions into tasks with types and dependencies.  
- **Explicit memory strategy** — Structured SQLite, evidence-first writes, keyword/metadata query API, clear limits.  
- **Budget awareness** — Token, tool, cost, and exploration caps enforced in code; responses and Dify prompt surface omissions.  
- **Documented trade-offs** — [`evaluation.md`](evaluation.md) covers SQLite vs vector RAG, budget semantics, and extension paths.

---

## 8. Limitations & future work

- **Scale** — Suited to small/medium structured memory; not a full vector-RAG stack.  
- **Budget model** — Rule-based planner + constraints (no RL); Dify layer adds prompt-level discipline.  
- **Extensions** — Vector rerank on top of SQLite candidates; richer planning policies; benchmarks on real research tasks.
