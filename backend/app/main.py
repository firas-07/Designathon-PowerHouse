"""FastAPI entrypoint. ONE port serves both the JSON API (/api/*) and the built React app (frontend/dist).

Run:  uvicorn app.main:app --port 8000     ->  http://localhost:8000
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from app.api import admin, auth, circulars, misc, review, work
from app.config import REPO_ROOT, get_settings
from app.db import engine, init_db
from app.models.tables import Circular
from app.services import seed
from app.services.errors import ApiError

settings = get_settings()
logging.basicConfig(level=settings.log_level)
log = logging.getLogger("regpilot")
DIST = REPO_ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with Session(engine) as session:
        seed.seed_reference_data(session)
        for c in session.exec(select(Circular).where(Circular.status == "processing")):  # server restarted mid-run
            c.status, c.error = "error", "Analysis was interrupted by a server restart. Run it again."
            session.add(c)
        session.commit()
        problems = seed.validate_reference_data(session)
        if problems:
            log.warning("Reference data problems: %s", problems)
    if not (DIST / "index.html").exists():
        log.warning("frontend/dist not found. Build it: cd frontend && npm install && npm run build")
    yield


app = FastAPI(title=f"{settings.app_name} API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def no_store_api(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"  # never cache who-am-i / data responses (matters after sign-out)
    return resp


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


for r in (auth.router, misc.router, circulars.router, work.router, review.router, admin.router):
    app.include_router(r)

# ── single-port frontend ────────────────────────────────────
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    """Serve the React app; unknown non-API paths fall back to index.html (client-side routing)."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    candidate = (DIST / path).resolve()
    if path and DIST in candidate.parents and candidate.is_file():
        return FileResponse(candidate)
    index = DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)


__all__ = ["app", "Path"]
