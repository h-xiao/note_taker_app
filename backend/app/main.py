from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import pyodbc

from app.config import get_settings
from app.routers import lookups, notes, quarterly, weekly

settings = get_settings()

app = FastAPI(
    title="Investment Team Notes API",
    version="0.1.0",
    description="API for capturing investment team notes and generating quarterly AI summaries.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api_cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(lookups.router)
app.include_router(notes.router)
app.include_router(weekly.router)
app.include_router(quarterly.router)


@app.exception_handler(pyodbc.Error)
def handle_pyodbc_error(_request, _exc: pyodbc.Error) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "Database connection failed. Verify SQL Server is running and "
                "check backend/.env DB settings (DB_SERVER, DB_DATABASE, DB_DRIVER)."
            )
        },
    )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
