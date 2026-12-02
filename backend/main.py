"""Forum API entry point.

Feature routers are registered here. This build covers users and
authentication; other slices add their routers in the same block.
"""
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.requests import Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from backend.core import config
from backend.core.exceptions import register_exception_handlers
from backend.db.database import read_one
<<<<<<< HEAD
from backend.routers import (
    admin_user_router,
    auth_router,
    reply_router,
    topic_router,
    user_router,
)
=======
from backend.routers import auth_router, user_router
from backend.routers import tag_router

>>>>>>> feature/tags

logger = logging.getLogger("forum")
FRONTEND_ROOT = Path(__file__).resolve().parents[1] / "frontend"
templates = Jinja2Templates(directory=str(FRONTEND_ROOT / "templates"))

app = FastAPI(
    title="Forum API",
    version="0.1.0",
    description="REST API for the forum.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(auth_router.router, prefix="/api")
app.include_router(user_router.router, prefix="/api")
<<<<<<< HEAD
app.include_router(admin_user_router.router, prefix="/api")
app.include_router(reply_router.router, prefix="/api")
app.include_router(topic_router.router_topic, prefix="/api")

app.mount(
    "/static",
    StaticFiles(directory=str(FRONTEND_ROOT / "static")),
    name="static",
)


@app.get("/", include_in_schema=False)
def frontend_home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )

=======
app.include_router(tag_router.router, prefix="/api")
app.include_router(tag_router.admin_router, prefix="/api")
>>>>>>> feature/tags

@app.get("/health", tags=["system"], summary="Check API and MariaDB connectivity")
def health():
    try:
        read_one("SELECT 1 AS ok")
    except Exception as exc:
        logger.warning("Database health check failed: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unavailable"},
        )
    return {"status": "ok", "database": "ok"}

