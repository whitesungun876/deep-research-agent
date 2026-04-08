from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS

from .schemas import Evidence
from .utils_tokens import truncate_to_tokens
from .utils_url import safe_http_url


def _now_iso() -> str:
    return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def _clean_text(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s


def _simplify_query(q: str) -> str:
    # Remove quotes and trim length to reduce strict matching / bot triggers.
    q = _clean_text(q)
    q = q.replace('"', "").replace("'", "")
    # If query is extremely long, keep the front (usually contains entities + intent).
    return q[:180]


def _normalize_hit(title: str, href: str, snippet: str) -> dict:
    return {
        "title": _clean_text(title),
        "href": href,
        "url": href,
        "body": _clean_text(snippet),
        "snippet": _clean_text(snippet),
    }


@dataclass
class RetrievalExecutor:
    max_search_hits: int = 5
    max_fetch_bytes: int = 120_000
    fetch_timeout_s: float = 12.0

    def web_search(self, query: str) -> list[dict]:
        """
        Best-effort web search.

        Strategy:
        1) Try DuckDuckGo (ddgs.text).
        2) If it errors or returns no results, retry once with a simplified query.
        3) If still empty, fall back to parsing Bing HTML SERP (best-effort, brittle but works in restricted networks).
        """

        def _ddg(q: str) -> list[dict]:
            out: list[dict] = []
            with DDGS() as ddgs:
                for r in ddgs.text(q, max_results=self.max_search_hits):
                    out.append(r)
            return out

        try:
            hits = _ddg(query)
            if hits:
                return hits
        except Exception:  # noqa: BLE001
            hits = []

        # Retry once with a less strict query
        q2 = _simplify_query(query)
        if q2 and q2 != query:
            try:
                hits = _ddg(q2)
                if hits:
                    return hits
            except Exception:  # noqa: BLE001
                hits = []

        # Fallback: Bing SERP HTML parse
        try:
            return self._bing_html_search(q2 or query)
        except Exception:  # noqa: BLE001
            return []

    def _bing_html_search(self, query: str) -> list[dict]:
        q = _simplify_query(query)
        if not q:
            return []
        url = "https://www.bing.com/search"
        headers = {"user-agent": "deep-research-agent/0.1"}
        with httpx.Client(timeout=self.fetch_timeout_s, follow_redirects=True, headers=headers) as client:
            r = client.get(url, params={"q": q})
            r.raise_for_status()
            html = r.text[: max(50_000, self.max_fetch_bytes)]

        soup = BeautifulSoup(html, "html.parser")
        hits: list[dict] = []

        # Typical Bing structure: <li class="b_algo"> ... <h2><a href="...">Title</a></h2> <div class="b_caption"><p>Snippet</p>
        for li in soup.select("li.b_algo"):
            a = li.select_one("h2 a[href]")
            if not a:
                continue
            href = (a.get("href") or "").strip()
            title = a.get_text(" ", strip=True)
            p = li.select_one(".b_caption p") or li.select_one("p")
            snippet = p.get_text(" ", strip=True) if p else ""
            if not href:
                continue
            hits.append(_normalize_hit(title=title, href=href, snippet=snippet))
            if len(hits) >= self.max_search_hits:
                break

        return hits

    async def fetch_url_text(self, url: str) -> str:
        async with httpx.AsyncClient(timeout=self.fetch_timeout_s, follow_redirects=True, headers={"user-agent": "deep-research-agent/0.1"}) as client:
            r = await client.get(url)
            r.raise_for_status()
            content = r.content[: self.max_fetch_bytes]
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = _clean_text(soup.get_text(" "))
        return text

    def extract_evidence_from_hit(self, entity: str, topic: str, hit: dict, fetched_text: str | None, model_hint: str) -> Evidence:
        url = hit.get("href") or hit.get("url") or ""
        title = hit.get("title") or ""
        snippet = hit.get("body") or hit.get("snippet") or ""

        # evidence_span: prefer a short slice of fetched text; fall back to the snippet.
        span_source = fetched_text or (title + " " + snippet)
        span_source = _clean_text(span_source)
        evidence_span = truncate_to_tokens(span_source, max_tokens=160, model=model_hint)

        claim = _clean_text(snippet) or _clean_text(title) or f"Relevant information about {entity} / {topic}."
        claim = truncate_to_tokens(claim, max_tokens=64, model=model_hint)

        return Evidence(
            evidence_id=f"ev_{uuid.uuid4().hex[:10]}",
            entity=entity,
            topic=topic,
            claim=claim,
            evidence_span=evidence_span,
            source_url=safe_http_url(url),
            source_type="web",
            retrieved_at=_now_iso(),
            confidence=0.7,
        )

