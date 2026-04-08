from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .schemas import Evidence, Synthesis
from .utils_url import safe_http_url


def _load_schema_sql() -> str:
    path = Path(__file__).resolve().parent / "db" / "schema.sql"
    return path.read_text(encoding="utf-8")


@dataclass
class RetrievedMemory:
    evidence: list[Evidence]
    synthesis: list[Synthesis]


class MemoryManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_load_schema_sql())
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def write_evidence(self, ev: Evidence) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO evidence(
              evidence_id, entity, topic, claim, evidence_span, source_url, source_type,
              retrieved_at, confidence, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                ev.evidence_id,
                ev.entity,
                ev.topic,
                ev.claim,
                ev.evidence_span,
                str(ev.source_url),
                ev.source_type,
                ev.retrieved_at,
                ev.confidence,
                int(time.time()),
            ),
        )
        self._conn.commit()

    def write_synthesis(self, syn: Synthesis) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO synthesis(
              synth_id, summary, derived_from_json, scope, time_range, open_questions_json, created_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                syn.synth_id,
                syn.summary,
                json.dumps(syn.derived_from, ensure_ascii=False),
                syn.scope,
                syn.time_range,
                json.dumps(syn.open_questions, ensure_ascii=False),
                int(time.time()),
            ),
        )
        self._conn.commit()

    def retrieve_memory(self, query: str, top_k: int = 8, entity: str | None = None, topic: str | None = None) -> RetrievedMemory:
        q = f"%{query.strip()}%"

        ev_where = ["(claim LIKE ? OR evidence_span LIKE ? OR entity LIKE ? OR topic LIKE ?)"]
        ev_params: list[Any] = [q, q, q, q]
        if entity:
            ev_where.append("entity = ?")
            ev_params.append(entity)
        if topic:
            ev_where.append("topic = ?")
            ev_params.append(topic)

        ev_rows = self._conn.execute(
            f"""
            SELECT * FROM evidence
            WHERE {' AND '.join(ev_where)}
            ORDER BY confidence DESC, created_at DESC
            LIMIT ?
            """,
            (*ev_params, top_k),
        ).fetchall()

        syn_where = ["(summary LIKE ? OR scope LIKE ?)"]
        syn_params: list[Any] = [q, q]
        syn_rows = self._conn.execute(
            f"""
            SELECT * FROM synthesis
            WHERE {' AND '.join(syn_where)}
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (*syn_params, max(3, top_k // 3)),
        ).fetchall()

        evidence = [
            Evidence(
                evidence_id=r["evidence_id"],
                entity=r["entity"],
                topic=r["topic"],
                claim=r["claim"],
                evidence_span=r["evidence_span"],
                source_url=safe_http_url(r["source_url"]),
                source_type=r["source_type"],
                retrieved_at=r["retrieved_at"],
                confidence=float(r["confidence"]),
            )
            for r in ev_rows
        ]

        synthesis = [
            Synthesis(
                synth_id=r["synth_id"],
                summary=r["summary"],
                derived_from=json.loads(r["derived_from_json"]),
                scope=r["scope"],
                time_range=r["time_range"],
                open_questions=json.loads(r["open_questions_json"]),
            )
            for r in syn_rows
        ]

        return RetrievedMemory(evidence=evidence, synthesis=synthesis)

    def start_research_run(self, run_id: str, query: str) -> None:
        now = int(time.time())
        self._conn.execute(
            """
            INSERT OR REPLACE INTO research_runs(run_id, query, status, result_json, created_at, updated_at)
            VALUES(?,?,?,?,?,?)
            """,
            (run_id, query, "running", None, now, now),
        )
        self._conn.commit()

    def finish_research_run(self, run_id: str, status: str, result_json: str | None) -> None:
        self._conn.execute(
            """
            UPDATE research_runs SET status=?, result_json=?, updated_at=?
            WHERE run_id=?
            """,
            (status, result_json, int(time.time()), run_id),
        )
        self._conn.commit()

    def get_research_run(self, run_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM research_runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return None
        return {
            "run_id": row["run_id"],
            "query": row["query"],
            "status": row["status"],
            "result_json": row["result_json"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
