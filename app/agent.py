from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass

from .constraints import ConstraintController
from .memory import MemoryManager
from .planner import Planner
from .retrieval import RetrievalExecutor
from .schemas import Evidence, PlanTask, ResearchRequest, ResearchResponse, Synthesis
from .settings import settings
from .synthesizer import Synthesizer
from .utils_tokens import estimate_tokens


def _entity_from_exploration_task(task: PlanTask) -> str:
    m = re.match(r"Collect\s+(.+?)\s+related evidence", task.task, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return "General"


@dataclass
class DeepResearchAgent:
    memory: MemoryManager

    async def run(self, req: ResearchRequest) -> ResearchResponse:
        run_id = uuid.uuid4().hex
        self.memory.start_research_run(run_id, req.query)
        try:
            ctrl = ConstraintController(req.budget)
            plan = Planner().plan(req.query, req.budget)
            retrieval = RetrievalExecutor(
                max_search_hits=settings.max_search_hits_per_query,
                max_fetch_bytes=settings.max_url_fetch_bytes,
            )
            prior = self.memory.retrieve_memory(req.query, top_k=settings.max_tool_results_in_memory)
            collected: list[Evidence] = []
            omitted: list[str] = []
            uncertainty: list[str] = []

            exploration_tasks = [t for t in plan if t.task_type == "exploration"]
            compression_skip_note = False

            for t in exploration_tasks:
                if ctrl.decide().decision == "STOP":
                    omitted.append(f"stopped_before_task:{t.id}")
                    break

                entity = _entity_from_exploration_task(t)
                topic = req.query[:200]
                search_q = f"{entity} {req.query}"[:500]

                try:
                    hits = retrieval.web_search(search_q)
                except Exception as exc:  # noqa: BLE001
                    uncertainty.append(f"search_failed:{entity}:{exc!s}")
                    hits = []

                ctrl.add_tool_call(1)
                ctrl.add_cost(settings.estimated_search_cost_usd)
                ctrl.add_tokens(estimate_tokens(search_q + json.dumps(hits)[:2000]))

                if ctrl.decide().decision == "STOP":
                    omitted.append(f"budget_after_search:{t.id}")
                    ctrl.add_exploration_round()
                    break

                need = t.evidence_needed
                got = 0
                for hit in hits:
                    if got >= need:
                        break
                    if ctrl.decide().decision == "STOP":
                        omitted.append(f"budget_mid_fetch:{t.id}")
                        break

                    url = hit.get("href") or hit.get("url") or ""
                    fetched = None
                    skip_fetch = ctrl.over_compression_trigger()
                    if skip_fetch and url and not compression_skip_note:
                        omitted.append("compression_trigger:skip_url_fetch_using_snippet_only")
                        compression_skip_note = True
                    if url and not skip_fetch:
                        try:
                            fetched = await retrieval.fetch_url_text(url)
                        except Exception:  # noqa: BLE001
                            fetched = None
                        ctrl.add_tool_call(1)
                        ctrl.add_cost(settings.estimated_fetch_cost_usd)
                        if fetched:
                            ctrl.add_tokens(estimate_tokens(fetched[:4000]))

                    ev = retrieval.extract_evidence_from_hit(
                        entity, topic, hit, fetched, settings.openai_model
                    )
                    self.memory.write_evidence(ev)
                    collected.append(ev)
                    got += 1

                ctrl.add_exploration_round()

            all_evidence = collected if collected else list(prior.evidence[: settings.max_tool_results_in_memory])

            synth = Synthesizer()
            out = synth.synthesize(req.query, all_evidence, omitted, uncertainty)

            syn = Synthesis(
                synth_id=f"syn_{uuid.uuid4().hex[:10]}",
                summary=out["answer"][:2000],
                derived_from=[e.evidence_id for e in all_evidence],
                scope=req.query[:512],
                time_range=None,
                open_questions=list(out.get("uncertainty_and_conflicts") or []),
            )
            self.memory.write_synthesis(syn)

            resp = ResearchResponse(
                answer=out["answer"],
                evidence_used=[e.model_dump(mode="json") for e in all_evidence],
                comparative_analysis=out.get("comparative_analysis"),
                forecast=out.get("forecast"),
                uncertainty_and_conflicts=list(out.get("uncertainty_and_conflicts") or []),
                omitted_due_to_constraints=list(out.get("omitted_due_to_constraints") or []),
                plan=plan,
                constraints=ctrl.snapshot(),
                run_id=run_id,
            )
            self.memory.finish_research_run(run_id, "ok", resp.model_dump_json())
            return resp
        except Exception as exc:  # noqa: BLE001
            self.memory.finish_research_run(run_id, "error", json.dumps({"error": str(exc)}, ensure_ascii=False))
            raise
