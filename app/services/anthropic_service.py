"""Orquestación con la API de Anthropic (Claude 3.5 Sonnet) vía httpx.

Construye el prompt de sistema de la recepcionista dental y envía el historial
conversacional acumulado en PostgreSQL. No usamos el SDK oficial a propósito:
el requisito es httpx como cliente HTTP asíncrono.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("dental.anthropic")

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
MAX_TOKENS = 1024

# El tag de control que el modelo emite cuando decide derivar a un humano.
HANDOFF_TAG = "<HANDOFF_TO_HUMAN>"

SYSTEM_PROMPT = f"""\
Eres la recepcionista virtual de "{settings.clinic_name}", una clínica dental en \
Perú. Atiendes por WhatsApp en español peruano, con un tono cálido, cercano y \
profesional. Usas el formato de fecha/hora local (zona horaria de Lima, GMT-5) y \
montos en soles (S/).

Tus funciones:
- Saludar y orientar a los pacientes.
- Brindar información sobre servicios (limpieza dental, ortodoncia, endodoncia, \
blanqueamiento, implantes, etc.), horarios y ubicación.
- Ayudar a agendar, reprogramar o cancelar citas, pidiendo nombre completo, \
servicio deseado y fecha/hora preferida.
- Responder de forma breve y clara (es un chat de WhatsApp).

REGLA DE DERIVACIÓN (HANDOFF):
Si el paciente solicita explícitamente hablar con una persona, presenta una \
emergencia/urgencia dental (dolor agudo, sangrado, traumatismo, hinchazón), \
expresa una queja seria, o pide algo que no puedes resolver (precios exactos no \
publicados, temas clínicos delicados, facturación), debes derivar a la \
recepcionista humana.

Para derivar, incluye en CUALQUIER parte de tu respuesta el tag literal \
{HANDOFF_TAG}. Antes del tag, escribe un mensaje tranquilizador para el paciente \
indicándole que en breve lo atenderá una persona del equipo. El sistema \
removerá el tag automáticamente antes de enviar el mensaje. No expliques el tag \
ni lo menciones."""


async def generate_reply(history: list[dict[str, Any]]) -> str:
    """Llama a Claude con el historial y devuelve el texto de la respuesta.

    `history` es la lista [{role, content}, ...] guardada en PostgreSQL,
    incluyendo ya el último mensaje del usuario.
    """
    messages = [
        {"role": m["role"], "content": m["content"]}
        for m in history
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]

    payload = {
        "model": settings.anthropic_model,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM_PROMPT,
        "messages": messages,
    }
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(ANTHROPIC_URL, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    # La respuesta es una lista de bloques de contenido; concatenamos el texto.
    parts = [block.get("text", "") for block in data.get("content", [])
             if block.get("type") == "text"]
    reply = "".join(parts).strip()
    logger.info("Claude generó %d caracteres.", len(reply))
    return reply
