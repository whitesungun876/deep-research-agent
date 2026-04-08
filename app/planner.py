from __future__ import annotations

import re
from dataclasses import dataclass

from .schemas import Budget, PlanTask


@dataclass
class Planner:
    """
    Lightweight planner: builds a structured task DAG only (no content generation).
    Uses simple heuristics (vendor detection / comparison / forecast) to produce a minimal viable plan.
    """

    def plan(self, query: str, budget: Budget) -> list[PlanTask]:
        q = query.strip()

        vendors = self._extract_vendors(q)
        if not vendors:
            vendors = ["General"]

        tasks: list[PlanTask] = []
        for v in vendors:
            tasks.append(
                PlanTask(
                    id=f"t_{self._slug(v)}",
                    task=f"Collect {v} related evidence",
                    task_type="exploration",
                    priority=1,
                    depends_on=[],
                    evidence_needed=2 if v != "General" else 3,
                    stop_condition=">=2 independent sources found",
                )
            )

        if len(vendors) >= 2:
            tasks.append(
                PlanTask(
                    id="t_comparison",
                    task="Compare positioning across entities",
                    task_type="verification",
                    priority=2,
                    depends_on=[t.id for t in tasks],
                    evidence_needed=max(3, len(vendors)),
                    stop_condition="evidence present for all entities",
                )
            )

        tasks.append(
            PlanTask(
                id="t_forecast",
                task="Generate forecast / implications with explicit uncertainty",
                task_type="synthesis",
                priority=3,
                depends_on=["t_comparison"] if any(t.id == "t_comparison" for t in tasks) else [t.id for t in tasks],
                evidence_needed=0,
                stop_condition="uncertainty explicitly reported",
            )
        )

        # Budget mapping: if tool calls are very limited, lower evidence requirements
        # so stop conditions remain reachable.
        if budget.max_tool_calls <= 4:
            for t in tasks:
                if t.task_type == "exploration":
                    t.evidence_needed = min(t.evidence_needed, 1)
                    t.stop_condition = ">=1 source found (tight budget)"

        return tasks

    def _extract_vendors(self, q: str) -> list[str]:
        # Very small heuristic: match common vendor names.
        candidates = [
            ("OpenAI", [r"\bopenai\b", r"OpenAI"]),
            ("Anthropic", [r"\banthropic\b", r"Anthropic"]),
            ("Google", [r"\bgoogle\b", r"Google"]),
            ("Microsoft", [r"\bmicrosoft\b", r"Microsoft"]),
            ("Meta", [r"\bmeta\b", r"Meta", r"Facebook"]),
        ]
        found: list[str] = []
        for name, pats in candidates:
            if any(re.search(p, q, flags=re.IGNORECASE) for p in pats):
                found.append(name)
        # De-dup while preserving order.
        out: list[str] = []
        for x in found:
            if x not in out:
                out.append(x)
        return out

    def _slug(self, s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")

