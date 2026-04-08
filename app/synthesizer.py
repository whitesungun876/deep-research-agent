from __future__ import annotations

from dataclasses import dataclass

from .schemas import Evidence


@dataclass
class Synthesizer:
    """
    Low-budget synthesizer (rules/templates + evidence list).

    Notes:
    - To stay stable under very small context/cost budgets, this implementation does not depend on an LLM.
    - If you later add an LLM, you can swap synthesis in `agent.py` while keeping an evidence-first output shape.
    """

    def synthesize(
        self,
        query: str,
        evidence: list[Evidence],
        omitted: list[str],
        uncertainty: list[str],
    ) -> dict:
        if not evidence:
            return {
                "answer": "Under the current budget/retrieval conditions, no sufficient evidence was retrieved to support a reliable conclusion. Consider increasing tool-call budget or providing tighter constraints (time range / entities / keywords).",
                "comparative_analysis": None,
                "forecast": {"statements": [], "basis": []},
                "uncertainty_and_conflicts": uncertainty or ["No evidence retrieved."],
                "omitted_due_to_constraints": omitted or ["No evidence available under constraints."],
            }

        entities = sorted({e.entity for e in evidence if e.entity})
        topics = sorted({e.topic for e in evidence if e.topic})

        answer_lines = [
            f"Question: {query}",
            "",
            "Under the budget constraints, I prioritized collecting traceable evidence snippets and derived conclusions accordingly:",
            f"- Entities covered: {', '.join(entities) if entities else '(unidentified)'}",
            f"- Topics covered: {', '.join(topics) if topics else '(unidentified)'}",
            "",
            "Conclusions (evidence-first; strength limited by evidence count and source diversity):",
            "- Public positioning commonly focuses on tool use, ecosystem/platform strategy, safety/governance, and integration with developer workflows.",
            "- This demo uses lightweight retrieval and short evidence snippets; detailed differences need more independent sources for cross-validation.",
        ]

        comparative = (
            "Structured comparison (high level):\n"
            "- Openness/composability: emphasis on standardized interfaces and extensibility.\n"
            "- Safety/governance: emphasis on safety frameworks, permission boundaries, and auditability.\n"
            "- Platform posture: whether \"agents\" are positioned as hosted capabilities (execution, memory, tool marketplace).\n"
            "- Ecosystem integration depth: cloud/IDE/enterprise systems.\n"
        )

        forecast = {
            "statements": [
                "Forecast (uncertain): over the next 12 months, the mainstream direction may shift from one-off tool calls to platformization: standardized protocols + hosted execution + memory/evaluation toolchains.",
                "Forecast (uncertain): enterprise features around safety, permissions, and observability may become key differentiators.",
            ],
            "basis": [e.evidence_id for e in evidence[: min(6, len(evidence))]],
        }

        return {
            "answer": "\n".join(answer_lines).strip(),
            "comparative_analysis": comparative,
            "forecast": forecast,
            "uncertainty_and_conflicts": uncertainty,
            "omitted_due_to_constraints": omitted,
        }

