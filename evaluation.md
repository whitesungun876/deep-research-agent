# Evaluation: Budget-Aware Deep Research Agent

This document evaluates the **actual implementation** in this repository: design choices, trade-offs, and gaps relative to a richer “ideal” system. It focuses on memory architecture, retrieval, synthesis, budget semantics, and how to evaluate or extend the agent.

---

## 1. Goals and Scope

**Implemented goals**

- Answer multi-entity / comparative-style research queries under **explicit request-level budgets** (`Budget` in [`app/schemas.py`](app/schemas.py)): `max_context_tokens`, `max_tool_calls`, `max_cost_usd`, `max_exploration_rounds`, plus **`compression_trigger_tokens`** (soft: skip URL fetch, snippet-only) and **`fallback_model_trigger_usd`** (observability flag for future LLM tiering; see §5).
- Maintain **traceable evidence** (`Evidence` with `source_url`, `claim`, `evidence_span`, `confidence`) and pass **omissions / search failures** into `omitted_due_to_constraints` and `uncertainty_and_conflicts` in [`ResearchResponse`](app/schemas.py).
- Favor **simple, inspectable** components: SQLite, heuristic planner, DuckDuckGo search + optional page fetch, template synthesis—no vector DB or LLM-in-the-loop for the core path.

**Non-goals in the current code**

- Maximal recall at any cost, or semantic retrieval over large corpora.
- A fully LLM-driven planner or tool-calling loop inside this service (orchestration can live in **Dify** via HTTP tools; see [`integrations/dify/openapi.yaml`](integrations/dify/openapi.yaml)).

---

## 2. Memory and Retrieval Design

### 2.1 Schema (what is stored)

Memory is **structured SQLite**, defined in [`app/db/schema.sql`](app/db/schema.sql) and managed by [`MemoryManager`](app/memory.py):

| Table | Role |
|--------|------|
| `evidence` | Atomic, citeable units: `evidence_id`, `entity`, `topic`, `claim`, `evidence_span`, `source_url`, `source_type`, `retrieved_at`, `confidence`, `created_at`. |
| `synthesis` | Higher-level write-ups with **`derived_from_json`** listing `evidence_id`s (enforced at write time by agent logic). |
| `research_runs` | Per-run metadata and optional cached `result_json` for clients (e.g. Dify) to poll by `run_id`. |

This is **evidence-first memory**, not raw chat transcripts.

### 2.2 Why SQLite + keyword / metadata retrieval (as implemented)

**Mechanism** ([`retrieve_memory`](app/memory.py)):

- **Evidence**: `WHERE` clause matches the user string against `claim`, `evidence_span`, `entity`, and `topic` using SQL `LIKE '%query%'`, optional equality filters on `entity` / `topic`, `ORDER BY confidence DESC, created_at DESC`, `LIMIT top_k`.
- **Synthesis**: `LIKE` on `summary` and `scope`, `ORDER BY created_at DESC`, limit `max(3, top_k // 3)`.

**Reasons this matches the project constraints**

- **Debuggability**: Rows are human-readable; you can inspect the DB or API [`POST /memory/query`](app/api/routes.py).
- **Small working set**: Sessions produce tens of evidence rows; brute keyword match is acceptable for a demo.
- **Low infra**: No embeddings, no reranker service.
- **Predictable behavior**: No stochastic vector neighbors; retrieval is deterministic given the DB contents.

**Trade-offs vs. vector RAG**

| Pros (current) | Cons (current) |
|----------------|----------------|
| Simple ops and introspection | No paraphrase / semantic match |
| Deterministic ranking for LIKE subset | Topic/entity normalization is shallow (planner sets `entity` from heuristics) |
| Easy to reason about limits (`top_k`) | Recall drops if query wording does not overlap stored text |

**Planned extension (not in repo)**

- Optional **hybrid** retrieval: keep the same tables; add embeddings and rerank **within** a keyword-filtered candidate set, preserving auditability.

### 2.3 Ingestion and truncation (retrieval → memory)

[`RetrievalExecutor`](app/retrieval.py):

- **Search**: DuckDuckGo text search, capped by `max_search_hits` (settings default 5).
- **Fetch**: HTTP GET with byte cap `max_fetch_bytes`, HTML → text via BeautifulSoup.
- **Evidence construction**: `claim` and `evidence_span` are **token-truncated** with `tiktoken` ([`truncate_to_tokens`](app/utils_tokens.py); max 64 / 160 tokens respectively, model hint from `openai_model` in settings). Invalid URLs are coerced via [`safe_http_url`](app/utils_url.py).

This keeps **per-evidence** text bounded even before session-level budgets apply.

### 2.4 Memory reuse during a run

[`DeepResearchAgent.run`](app/agent.py):

1. Loads **prior** memory with `retrieve_memory(req.query, top_k=settings.max_tool_results_in_memory)` (default 8).
2. After exploration, if **no new** evidence was collected, falls back to `prior.evidence[:max_tool_results_in_memory]` for synthesis.

So the agent can **reuse** past evidence when the current crawl yields nothing, without re-querying the web.

---

## 3. Planner and Task Decomposition

[`Planner`](app/planner.py) is **non-LLM**:

- Extracts a small set of **vendor names** (regex/heuristics over the user query); if none match, uses a single **General** exploration task.
- Emits `PlanTask` objects: exploration per entity, optional `t_comparison`, and `t_forecast` (synthesis-oriented).
- **Budget coupling**: if `budget.max_tool_calls <= 4`, exploration tasks’ `evidence_needed` and `stop_condition` are relaxed so the plan does not assume unreachable evidence counts.

The returned `plan` is attached to **`ResearchResponse`** for transparency. The agent **does not** execute verification/synthesis tasks as separate retrieval phases; it runs **exploration** tasks only, then synthesizes once. That is a deliberate simplification: the DAG documents intent more than a full multi-phase executor.

---

## 4. Synthesis Strategy: What the Code Actually Does

### 4.1 Current implementation: template synthesizer (no LLM)

[`Synthesizer.synthesize`](app/synthesizer.py) is **rule/template-based**:

- Aggregates entities and topics from evidence.
- Fills a fixed narrative for `answer`, a static rubric for `comparative_analysis`, and template `forecast.statements` with `basis` pointing to `evidence_id`s.
- Passes through `uncertainty` (e.g. search failures from the agent) and `omitted` (budget strings from the agent).

The docstring states that an **LLM-backed** synthesizer could be swapped in from [`agent.py`](app/agent.py) while keeping the same output shape—**that swap is not implemented** in this branch.

### 4.2 Why this still satisfies a “budget-aware demo” narrative

- **Stability**: No API keys required for synthesis; runs are reproducible.
- **Schema alignment**: Output still maps to `ResearchResponse` fields expected by clients (Dify, curl, [`static/demo.html`](static/demo.html)).
- **Honest limitation**: Nuanced conflict resolution and open-ended prose are **not** produced by reasoning over evidence text line-by-line; templates approximate structure only.

### 4.3 If you adopt LLM synthesis later

Keep **evidence** as structured input; use a single chat completion with a strict JSON or tool schema mirroring `ResearchResponse` subsets. Then:

- Charge **token_cost** from real prompt/completion tokens.
- Apply the same **truncation** of evidence list / span length before the call to respect `max_context_tokens` as *LLM* context, not only as the current “estimated retrieval budget” (see §5).

---

## 5. Budget Semantics (Implemented vs. Declared)

### 5.1 Naming: “context tokens” vs. LLM context

**In this repository, `max_context_tokens` is a session-level retrieval budget**, not the token count of a single LLM prompt:

- The agent accumulates `tokens_used` via `tiktoken` estimates over **search query + truncated SERP JSON + truncated fetched HTML text** ([`DeepResearchAgent`](app/agent.py), [`estimate_tokens`](app/utils_tokens.py)).
- The synthesizer is **template-based** ([`Synthesizer`](app/synthesizer.py)); no completion API is called on the hot path.

If a rubric requires “≤2K tokens **in one LLM call**,” either add an LLM step and **separately** cap/truncate the evidence package you pass into that call, or rename/split budget fields in the API so “retrieval tokens” and “model context tokens” are not conflated.

### 5.2 Hard stops (`ConstraintController.decide`)

[`ConstraintController.decide`](app/constraints.py) returns `STOP` when any **hard** limit is hit:

- `tool_calls_used >= max_tool_calls`
- `tokens_used >= max_context_tokens`
- `cost_used >= max_cost_usd`
- `exploration_rounds_used >= max_exploration_rounds`

[`DeepResearchAgent`](app/agent.py) accounting:

- **After each `web_search`**: `add_tool_call(1)`; `add_cost(settings.estimated_search_cost_usd)`; `add_tokens(...)`.
- **After each URL fetch** (when not skipped by compression—see §5.3): `add_tool_call(1)`; `add_cost(settings.estimated_fetch_cost_usd)`; optional `add_tokens` on body text.
- **End of each exploration task** (each entity-style task): `add_exploration_round()` so `max_exploration_rounds` caps how many such tasks run. If the session stops right after search due to token/cost/tool limits, a round is still counted so “partial” tasks consume the round budget.
- Before continuing, `decide()`; on `STOP`, reasons are surfaced via `omitted_due_to_constraints` (e.g. `stopped_before_task:*`, `budget_after_search:*`, `budget_mid_fetch:*`).

**Cost model:** Dollar amounts are **configurable estimates** (`estimated_search_cost_usd`, `estimated_fetch_cost_usd` in [`app/settings.py`](app/settings.py) / env), not live invoices. Tune them to approximate SerpAPI, proxy egress, or future paid search. When you add LLM calls, call `add_cost` with actual or estimated completion pricing there.

### 5.3 Soft limits (implemented vs. reserved)

| `Budget` field | Behavior in code |
|----------------|------------------|
| `compression_trigger_tokens` | **Soft (implemented):** when `tokens_used >= compression_trigger_tokens`, the agent **stops issuing HTTP fetches** and builds evidence from SERP snippets only; adds `compression_trigger:skip_url_fetch_using_snippet_only` to `omitted` once per session. No merge/compress of working memory yet. |
| `fallback_model_trigger_usd` | **Observability only:** snapshot includes `over_fallback_model_cost_trigger` (`cost_used >= fallback_model_trigger_usd`). There is **no** second model in-repo; wire this when you add LLM tiers. |
| `max_exploration_rounds` | **Hard (implemented):** enforced in `decide()`; incremented per exploration task in the agent loop. |

### 5.3 Unified cost metric (design note)

A useful offline metric remains:

\[
\text{research\_cost} = \alpha \cdot \text{token\_proxy} + \beta \cdot \text{tool\_calls}
\]

where `token_proxy` is the agent’s `tokens_used` and `tool_calls` is `tool_calls_used`. This repo does **not** normalize α, β to 1.0 automatically; you set them when plotting experiments. Once LLM calls exist, replace `token_proxy` with **actual** billed tokens.

### 5.4 When budget is tight (actual behavior)

- **No** merge of multiple working-memory summaries into one compressed blob (beyond skipping fetches past the compression trigger).
- **Stop** further search/fetch (or exploration tasks) when hard limits hit; **continue** to synthesize with whatever evidence exists (or prior memory).
- Synthesizer includes **`omitted_due_to_constraints`** so the user sees budget-induced gaps.

---

## 6. External Orchestration (Dify)

Routing “when to call research” and user-facing chat can live in **Dify** using the OpenAPI tool definition in [`integrations/dify/openapi.yaml`](integrations/dify/openapi.yaml). This service exposes:

- `POST /research`, `POST /memory/query`, `POST /memory/evidence`, `GET /health`, `GET /research/runs/{run_id}` ([`app/api/routes.py`](app/api/routes.py)).

Memory **management** (persistent store) remains in **SQLite** on the API host; Dify holds **conversation** state, not the evidence DB.

---

## 7. Evaluation Setup (How to Run Experiments)

### 7.1 Answer quality

- **Task coverage**: Compare `ResearchResponse.plan` to `answer`—does the narrative acknowledge each exploration entity? (Template synthesis may be shallow; use a rubric.)
- **Groundedness**: Check `evidence_used` / `forecast.basis` vs. claims; note that template text may **over-generalize** relative to spans.
- **Structure**: Response includes `comparative_analysis`, `forecast`, `uncertainty_and_conflicts`, `omitted_due_to_constraints`.

**Method**: Small fixed query set + human checklist (or LLM-as-judge with caution).

### 7.2 Retrieval and memory quality

- **Recall @ manual pool**: For each query, list gold URLs or domains; see if any hit appears in `evidence_used`.
- **Diversity**: Count distinct `source_url` hosts per run.
- **Reuse**: Run the same query twice; second run should hit `prior` evidence path if the first run wrote rows and keywords overlap.

### 7.3 Budget and efficiency

Log per session (from `ResearchResponse.constraints`):

- `tokens_used`, `token_limit`
- `tool_calls_used`, `tool_call_limit`
- `cost_used`, `cost_limit` (now driven by estimated search/fetch costs unless you override env to `0`)
- `exploration_rounds_used`, `max_exploration_rounds`
- `over_compression_trigger`, `over_fallback_model_cost_trigger`

**Ablations** (conceptual; implement via branches or config):

1. **No prior memory** (disable `retrieve_memory` prefetch).
2. **Truncation off** (unsafe for production; stress test only).
3. **Current hybrid**: structured evidence + synthesis rows + `derived_from` pointers.

Compare average `tokens_used` / `tool_calls_used` vs. rubric scores.

### 7.4 Robustness and failure modes

- **Search failures** appear in `uncertainty_and_conflicts` (`search_failed:...`).
- **Budget stops** appear in `omitted_due_to_constraints`.
- **Conflicting evidence**: Not explicitly detected; template synthesis does not surface pairwise contradictions—a known gap.

---

## 8. Key Trade-offs (Summary)

| Choice | Benefit | Cost |
|--------|---------|------|
| SQLite + `LIKE` retrieval | Simple, inspectable, deterministic | Weak semantic recall |
| Heuristic planner | Fast, no LLM cost | Limited to vendor-style decomposition |
| Template synthesizer | Stable, no keys | Limited nuance; not “LLM report” quality |
| Token budget on retrieval text | Bounds crawl/search work | Not equal to LLM context until you add LLM |
| Evidence + synthesis tables | Auditable, reusable | More schema work than chat-only logs |

---

## 9. Checklist: Documentation vs. Code

| Claim | Status in this repo |
|--------|---------------------|
| Structured evidence memory | Yes (`evidence`, `synthesis`, `research_runs`) |
| Keyword / metadata retrieval | Yes (`LIKE` + optional filters) |
| Multi-part decomposition | Partial (heuristic planner, not full LLM DAG execution) |
| Strict `max_tool_calls` / retrieval token proxy | Yes |
| `max_cost_usd` enforced | Yes, via `add_cost` + env-tunable estimates per search/fetch |
| `max_exploration_rounds` enforced | Yes (`decide` + per-task `add_exploration_round`) |
| `compression_trigger_tokens` | Soft: skip fetches, snippet-only evidence |
| `fallback_model_trigger_usd` | Snapshot flag only; model switching not implemented |
| `max_context_tokens` = LLM prompt size | **No** — retrieval-session estimate unless you add LLM and redefine budgets |
| LLM synthesis | **Not implemented** (templates only) |
| Dify / generic HTTP orchestration | Yes (OpenAPI + HTTP API; n8n-equivalent = HTTP Request node) |

This file should be updated whenever budget accounting or synthesis is upgraded so grading and demos stay aligned with behavior.
