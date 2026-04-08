from __future__ import annotations

from pydantic import BaseModel, Field

from ..schemas import Evidence


class MemoryQueryBody(BaseModel):
    query: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=8, ge=1, le=50)
    entity: str | None = None
    topic: str | None = None


class MemoryQueryResponse(BaseModel):
    evidence: list[dict]
    synthesis: list[dict]


class ResearchRunStatusResponse(BaseModel):
    run_id: str
    query: str
    status: str
    result: dict | None = None
    created_at: int
    updated_at: int


class EvidenceIngestBody(Evidence):
    """Same shape as `Evidence`, for Dify tools or other HTTP clients to ingest a single evidence record."""
