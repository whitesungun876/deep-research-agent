from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router as api_router

_ROOT = Path(__file__).resolve().parent.parent
_STATIC = _ROOT / "static"

app = FastAPI(
    title="Deep Research Agent",
    description="Budget-aware deep retrieval + memory API (integrates with Dify custom tools)",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/")
def serve_demo():
    index = _STATIC / "demo.html"
    if index.is_file():
        return FileResponse(index)
    return {"message": "Deep Research Agent API", "docs": "/docs"}


if _STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")
