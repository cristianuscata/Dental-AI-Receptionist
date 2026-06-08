"""Acceso a PostgreSQL mediante un pool asíncrono de asyncpg.

Expone:
  - init_db_pool() / close_db_pool(): ciclo de vida del pool (lifespan).
  - Funciones de alto nivel sobre `user_sessions` y `appointments` usadas por
    los servicios. Todo el SQL vive aquí para mantener las rutas/servicios
    libres de detalles de persistencia.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

import asyncpg

from app.config import settings

logger = logging.getLogger("dental.db")

# Pool global. Se inicializa en el lifespan de FastAPI (app/main.py).
_pool: Optional[asyncpg.Pool] = None


async def init_db_pool() -> None:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=settings.database_url,
            min_size=1,
            max_size=10,
            command_timeout=30,
        )
        logger.info("Pool de PostgreSQL inicializado.")


async def close_db_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Pool de PostgreSQL cerrado.")


def _require_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("El pool de la base de datos no está inicializado.")
    return _pool


# ---------------------------------------------------------------------------
# user_sessions
# ---------------------------------------------------------------------------
async def get_or_create_session(
    phone_number: str,
    contact_name: Optional[str] = None,
) -> dict[str, Any]:
    """Devuelve la sesión del paciente; la crea (modo 'ai') si no existe."""
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO user_sessions (phone_number, contact_name)
            VALUES ($1, $2)
            ON CONFLICT (phone_number) DO UPDATE
                SET contact_name = COALESCE(EXCLUDED.contact_name,
                                            user_sessions.contact_name)
            RETURNING id, phone_number, message_history, mode, contact_name;
            """,
            phone_number,
            contact_name,
        )
    return _row_to_session(row)


async def get_session(phone_number: str) -> Optional[dict[str, Any]]:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, phone_number, message_history, mode, contact_name
            FROM user_sessions
            WHERE phone_number = $1;
            """,
            phone_number,
        )
    return _row_to_session(row) if row else None


async def set_mode(phone_number: str, mode: str) -> None:
    """Fuerza el modo conversacional ('ai' | 'human')."""
    pool = _require_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE user_sessions
            SET mode = $2::conversation_mode
            WHERE phone_number = $1;
            """,
            phone_number,
            mode,
        )


async def append_message(phone_number: str, role: str, content: str) -> None:
    """Añade un mensaje { role, content } al historial JSONB de la sesión.

    Usa jsonb concatenación a nivel de SQL para evitar condiciones de carrera
    de leer-modificar-escribir desde Python.
    """
    pool = _require_pool()
    entry = json.dumps([{"role": role, "content": content}])
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE user_sessions
            SET message_history = message_history || $2::jsonb
            WHERE phone_number = $1;
            """,
            phone_number,
            entry,
        )


# ---------------------------------------------------------------------------
# appointments
# ---------------------------------------------------------------------------
async def create_appointment(
    phone_number: str,
    patient_name: Optional[str],
    service: Optional[str],
    appointment_datetime: Optional[str],
    notes: Optional[str] = None,
) -> dict[str, Any]:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO appointments
                (phone_number, patient_name, service, appointment_datetime, notes)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING id, phone_number, patient_name, service,
                      appointment_datetime, status, notes;
            """,
            phone_number,
            patient_name,
            service,
            appointment_datetime,
            notes,
        )
    return dict(row)


def _row_to_session(row: Optional[asyncpg.Record]) -> dict[str, Any]:
    if row is None:
        return {}
    data = dict(row)
    # asyncpg devuelve JSONB como str; lo normalizamos a lista de dicts.
    history = data.get("message_history")
    if isinstance(history, str):
        data["message_history"] = json.loads(history)
    elif history is None:
        data["message_history"] = []
    return data
