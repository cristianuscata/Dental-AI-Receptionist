"""Punto de entrada de la aplicación FastAPI.

Bot de WhatsApp para una clínica dental (Perú) bajo el modelo de Coexistencia
de Meta, con orquestación de Claude 3.5 Sonnet y handoff a humano.

Ejecutar en local:
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import close_db_pool, init_db_pool
from app.routes import webhook

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("dental.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestiona el ciclo de vida del pool de PostgreSQL."""
    await init_db_pool()
    logger.info("Aplicación iniciada para '%s'.", settings.clinic_name)
    try:
        yield
    finally:
        await close_db_pool()
        logger.info("Aplicación detenida.")


app = FastAPI(
    title="Dental AI Receptionist",
    description="Bot de WhatsApp con IA (Claude) y handoff a humano · Coexistencia Meta.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(webhook.router)


@app.get("/health", tags=["infra"])
async def health() -> dict[str, str]:
    """Endpoint de salud para chequeos de readiness/liveness."""
    return {"status": "ok", "clinic": settings.clinic_name}
