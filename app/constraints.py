from __future__ import annotations

from dataclasses import dataclass

from .schemas import Budget, Decision


@dataclass
class RuntimeState:
    tokens_used: int = 0
    tool_calls_used: int = 0
    cost_used: float = 0.0
    exploration_rounds_used: int = 0


class ConstraintController:
    def __init__(self, budget: Budget):
        self.budget = budget
        self.state = RuntimeState()

    def snapshot(self) -> dict:
        b = self.budget
        s = self.state
        return {
            "tokens_used": s.tokens_used,
            "token_limit": b.max_context_tokens,
            "tool_calls_used": s.tool_calls_used,
            "tool_call_limit": b.max_tool_calls,
            "cost_used": s.cost_used,
            "cost_limit": b.max_cost_usd,
            "exploration_rounds_used": s.exploration_rounds_used,
            "max_exploration_rounds": b.max_exploration_rounds,
            "compression_trigger_tokens": b.compression_trigger_tokens,
            "over_compression_trigger": self.over_compression_trigger(),
            "fallback_model_trigger_usd": b.fallback_model_trigger_usd,
            "over_fallback_model_cost_trigger": s.cost_used >= b.fallback_model_trigger_usd,
        }

    def add_tokens(self, n: int) -> None:
        self.state.tokens_used += max(0, int(n))

    def add_tool_call(self, n: int = 1) -> None:
        self.state.tool_calls_used += max(0, int(n))

    def add_cost(self, usd: float) -> None:
        self.state.cost_used += max(0.0, float(usd))

    def add_exploration_round(self) -> None:
        self.state.exploration_rounds_used += 1

    def over_compression_trigger(self) -> bool:
        return self.state.tokens_used >= self.budget.compression_trigger_tokens

    def decide(self, evidence_sufficient: bool = False) -> Decision:
        b = self.budget
        s = self.state
        if s.tool_calls_used >= b.max_tool_calls:
            return Decision(decision="STOP", reason="budget_exhausted:tool_calls")
        if s.tokens_used >= b.max_context_tokens:
            return Decision(decision="STOP", reason="budget_exhausted:context_tokens")
        if s.cost_used >= b.max_cost_usd:
            return Decision(decision="STOP", reason="budget_exhausted:cost")
        if s.exploration_rounds_used >= b.max_exploration_rounds:
            return Decision(decision="STOP", reason="budget_exhausted:exploration_rounds")
        if evidence_sufficient:
            return Decision(decision="STOP", reason="evidence_sufficient")
        return Decision(decision="CONTINUE", reason="within_budget")

