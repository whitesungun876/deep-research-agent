from __future__ import annotations

from dataclasses import dataclass

import httpx

from .schemas import ResearchRequest, ResearchResponse


@dataclass
class DeepResearchApiClient:
    """Lightweight HTTP client for calling this API from scripts/services."""

    base_url: str
    timeout_s: float = 120.0

    def __post_init__(self) -> None:
        self._base = self.base_url.rstrip("/")

    def research(self, req: ResearchRequest) -> ResearchResponse:
        with httpx.Client(base_url=self._base, timeout=self.timeout_s) as client:
            r = client.post("/research", json=req.model_dump(mode="json"))
            r.raise_for_status()
            return ResearchResponse.model_validate(r.json())

    def memory_query(self, query: str, top_k: int = 8, entity: str | None = None, topic: str | None = None) -> dict:
        with httpx.Client(base_url=self._base, timeout=30.0) as client:
            r = client.post(
                "/memory/query",
                json={"query": query, "top_k": top_k, "entity": entity, "topic": topic},
            )
            r.raise_for_status()
            return r.json()

    def health(self) -> dict:
        with httpx.Client(base_url=self._base, timeout=10.0) as client:
            r = client.get("/health")
            r.raise_for_status()
            return r.json()
