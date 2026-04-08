# Dify "Code" node example: call this service via httpx
# Assumed input variable: query: str

import httpx  # noqa: INP001

BASE = "http://your-api-host:8000"


def main(query: str) -> dict:
    payload = {
        "query": query,
        "budget": {
            "max_context_tokens": 2000,
            "max_tool_calls": 8,
            "max_cost_usd": 0.05,
        },
    }
    with httpx.Client(timeout=120.0) as client:
        r = client.post(f"{BASE}/research", json=payload)
        r.raise_for_status()
        return r.json()
