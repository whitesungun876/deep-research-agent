from __future__ import annotations

import json
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ..agent import DeepResearchAgent
from ..memory import MemoryManager
from ..schemas import ResearchRequest, ResearchResponse
from ..settings import settings
from .schemas_http import EvidenceIngestBody, MemoryQueryBody, MemoryQueryResponse, ResearchRunStatusResponse

router = APIRouter()


@lru_cache(maxsize=1)
def _memory() -> MemoryManager:
    return MemoryManager(settings.memory_db_path)


def _agent() -> DeepResearchAgent:
    return DeepResearchAgent(memory=_memory())


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/research", response_model=ResearchResponse)
async def research(req: ResearchRequest) -> ResearchResponse:
    return await _agent().run(req)


@router.post("/memory/query", response_model=MemoryQueryResponse)
def memory_query(body: MemoryQueryBody) -> MemoryQueryResponse:
    mem = _memory()
    r = mem.retrieve_memory(body.query, top_k=body.top_k, entity=body.entity, topic=body.topic)
    return MemoryQueryResponse(
        evidence=[e.model_dump(mode="json") for e in r.evidence],
        synthesis=[s.model_dump(mode="json") for s in r.synthesis],
    )


@router.post("/memory/evidence")
def memory_ingest_evidence(body: EvidenceIngestBody) -> dict[str, str]:
    _memory().write_evidence(body)
    return {"status": "written", "evidence_id": body.evidence_id}


@router.get("/research/runs/{run_id}", response_model=ResearchRunStatusResponse)
def get_run(run_id: str) -> ResearchRunStatusResponse:
    row = _memory().get_research_run(run_id)
    if not row:
        raise HTTPException(status_code=404, detail="run not found")
    parsed: dict | None = None
    if row.get("result_json"):
        try:
            parsed = json.loads(row["result_json"])
        except json.JSONDecodeError:
            parsed = {"raw": row["result_json"]}
    return ResearchRunStatusResponse(
        run_id=row["run_id"],
        query=row["query"],
        status=row["status"],
        result=parsed,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
