from __future__ import annotations

from dataclasses import dataclass

import tiktoken


@dataclass(frozen=True)
class TokenBudget:
    max_context_tokens: int
    compression_trigger_tokens: int


def estimate_tokens(text: str, model: str = "gpt-4o-mini") -> int:
    # tiktoken doesn't always have exact encodings for all models; fall back.
    try:
        enc = tiktoken.encoding_for_model(model)
    except Exception:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def truncate_to_tokens(text: str, max_tokens: int, model: str = "gpt-4o-mini") -> str:
    if max_tokens <= 0:
        return ""
    try:
        enc = tiktoken.encoding_for_model(model)
    except Exception:
        enc = tiktoken.get_encoding("cl100k_base")
    ids = enc.encode(text)
    if len(ids) <= max_tokens:
        return text
    return enc.decode(ids[:max_tokens])

