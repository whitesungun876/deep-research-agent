from __future__ import annotations

from pydantic import HttpUrl, TypeAdapter


def safe_http_url(raw: str | None) -> HttpUrl:
    u = (raw or "").strip()
    if not u:
        return TypeAdapter(HttpUrl).validate_python("https://example.com/unknown-source")
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    try:
        return TypeAdapter(HttpUrl).validate_python(u)
    except Exception:
        return TypeAdapter(HttpUrl).validate_python("https://example.com/invalid-url")
