"""Forum API entry point.

This skeleton only exposes a database health check. Feature routers are added
here as the team implements them (see the comment at the bottom of the file).
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.db.database import read_one



logger = logging.getLogger("forum")

app = FastAPI(
    title="Forum API",
    version="0.1.0",
    description="REST API for the forum. Users and authentication are in progress.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


# Register feature routers here as they are implemented, for example:
# from backend.routers import user_router
# app.include_router(user_router.router, prefix="/api")

from backend.routers import reply_router
app.include_router(reply_router.router, prefix="/api")
