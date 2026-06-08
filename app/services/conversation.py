"""Orquestación del flujo conversacional (se ejecuta en BackgroundTasks).

Responsabilidades:
  - Procesar un mensaje entrante del paciente (modo 'ai').
  - Detectar el tag <HANDOFF_TO_HUMAN> en la respuesta del LLM, limpiarlo,
    cambiar la sesión a 'human' y emitir el "Handoff Packet".
  - Procesar el eco de la recepcionista (Coexistencia) forzando modo 'human'.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from app import database as db
from app.services import whatsapp
from app.services.anthropic_service import HANDOFF_TAG, generate_reply

logger = logging.getLogger("dental.conversation")


async def handle_incoming_message(
    phone_number: str,
    text: str,
    contact_name: str | None = None,
) -> None:
    """Procesa un mensaje del paciente. Pensado para BackgroundTasks.

    Envuelto en try/except: como corre en segundo plano, ninguna excepción
    debe propagarse sin registrarse.
    """
    try:
        session = await db.get_or_create_session(phone_number, contact_name)

        # Guardamos siempre el mensaje del paciente en el historial.
        await db.append_message(phone_number, "user", text)

        # Si la conversación está en manos humanas, el bot NO responde.
        if session.get("mode") == "human":
            logger.info(
                "Sesión %s en modo 'human'; el bot no responde.", phone_number
            )
            return

        # Historial actualizado (incluye el mensaje recién guardado).
        fresh = await db.get_session(phone_number)
        history = fresh.get("message_history", []) if fresh else []

        raw_reply = await generate_reply(history)

        if HANDOFF_TAG in raw_reply:
            await _process_handoff(phone_number, raw_reply, fresh)
        else:
            await db.append_message(phone_number, "assistant", raw_reply)
            await whatsapp.send_text_message(phone_number, raw_reply)

    except Exception:  # noqa: BLE001 — frontera de tarea en segundo plano
        logger.exception(
            "Fallo procesando el mensaje entrante de %s.", phone_number
        )


async def handle_staff_echo(
    business_number: str,
    patient_number: str,
    text: str,
) -> None:
    """Procesa el eco de un mensaje enviado por la recepcionista (Coexistencia).

    Fuerza la sesión a modo 'human' y guarda la respuesta del personal en el
    historial como turno 'assistant', para que el contexto quede completo.
    """
    try:
        await db.get_or_create_session(patient_number)
        await db.set_mode(patient_number, "human")
        await db.append_message(patient_number, "assistant", text)
        logger.info(
            "Eco de coexistencia: sesión %s forzada a 'human' por respuesta "
            "manual del personal.",
            patient_number,
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "Fallo procesando el eco del personal para %s.", patient_number
        )


# ---------------------------------------------------------------------------
# Handoff
# ---------------------------------------------------------------------------
async def _process_handoff(
    phone_number: str,
    raw_reply: str,
    session: dict | None,
) -> None:
    """Limpia el tag, conmuta a 'human', notifica al paciente y loguea el packet."""
    clean_reply = raw_reply.replace(HANDOFF_TAG, "").strip()

    # 1) Conmutar la sesión a modo humano de inmediato.
    await db.set_mode(phone_number, "human")

    # 2) Guardar la respuesta (ya limpia) en el historial.
    if clean_reply:
        await db.append_message(phone_number, "assistant", clean_reply)

    # 3) Enviar al paciente el texto SIN el tag.
    if clean_reply:
        await whatsapp.send_text_message(phone_number, clean_reply)

    # 4) Disparar el "Handoff Packet" para el personal clínico (log JSON).
    _emit_handoff_packet(phone_number, clean_reply, session)


def _emit_handoff_packet(
    phone_number: str,
    last_reply: str,
    session: dict | None,
) -> None:
    """Simula la notificación al personal clínico con un paquete JSON detallado."""
    history = session.get("message_history", []) if session else []
    packet = {
        "event": "HANDOFF_TO_HUMAN",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "patient": {
            "phone_number": phone_number,
            "name": (session or {}).get("contact_name"),
        },
        "reason": "El asistente de IA derivó la conversación a un humano.",
        "last_bot_message": last_reply,
        "conversation_history": history,
        "action_required": "Un miembro del personal debe continuar la conversación "
                            "desde la app de WhatsApp Business.",
    }
    logger.warning(
        "HANDOFF PACKET\n%s",
        json.dumps(packet, ensure_ascii=False, indent=2),
    )
