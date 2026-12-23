import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import engine
from app.routers import (
    auth,
    blockers,
    dashboard,
    dependencies,
    directory,
    handoffs,
    initiatives,
    interventions,
    me,
    participations,
    portfolio,
    tasks,
    templates,
)
from app.services.errors import ServiceError

app = FastAPI(title="PeopleFlow", version="0.1.0")

_origins = [o.strip() for o in os.environ.get("CORS_ORIGIN", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(me.router, prefix=API_PREFIX)
app.include_router(handoffs.router, prefix=API_PREFIX)
app.include_router(initiatives.router, prefix=API_PREFIX)
app.include_router(tasks.router, prefix=API_PREFIX)
app.include_router(dependencies.router, prefix=API_PREFIX)
app.include_router(blockers.router, prefix=API_PREFIX)
app.include_router(participations.router, prefix=API_PREFIX)
app.include_router(directory.router, prefix=API_PREFIX)
app.include_router(dashboard.router, prefix=API_PREFIX)
app.include_router(templates.router, prefix=API_PREFIX)
app.include_router(portfolio.router, prefix=API_PREFIX)
app.include_router(interventions.router, prefix=API_PREFIX)
