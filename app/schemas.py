from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Budget(BaseModel):
    max_context_tokens: int = Field(default=2000, ge=512, le=32_000)
    max_tool_calls: int = Field(default=8, ge=0, le=100)
    max_cost_usd: float = Field(default=0.05, ge=0.0, le=10.0)

    compression_trigger_tokens: int = Field(default=1600, ge=256, le=32_000)
    fallback_model_trigger_usd: float = Field(default=0.04, ge=0.0, le=10.0)
    max_exploration_rounds: int = Field(default=3, ge=0, le=50)


TaskType = Literal["exploration", "verification", "synthesis"]


class PlanTask(BaseModel):
    id: str
    task: str
    task_type: TaskType
    priority: int = Field(ge=1, le=10, default=1)
    depends_on: list[str] = Field(default_factory=list)
    evidence_needed: int = Field(default=0, ge=0, le=20)
    stop_condition: str


class Evidence(BaseModel):
    evidence_id: str
    entity: str
    topic: str
    claim: str
    evidence_span: str
    source_url: HttpUrl
    source_type: Literal["web"] = "web"
    retrieved_at: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.7)


class Synthesis(BaseModel):
    synth_id: str
    summary: str
    derived_from: list[str]
    scope: str
    time_range: str | None = None
    open_questions: list[str] = Field(default_factory=list)


class ResearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=10_000)
    budget: Budget = Field(default_factory=Budget)


class Decision(BaseModel):
    decision: Literal["CONTINUE", "PIVOT", "STOP"]
    reason: str


class ResearchResponse(BaseModel):
    answer: str
    evidence_used: list[dict]
    comparative_analysis: str | None = None
    forecast: dict | None = None
    uncertainty_and_conflicts: list[str] = Field(default_factory=list)
    omitted_due_to_constraints: list[str] = Field(default_factory=list)
    plan: list[PlanTask]
    constraints: dict
    run_id: str | None = None

