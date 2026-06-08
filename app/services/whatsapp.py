"""Cliente para enviar mensajes salientes vía WhatsApp Cloud API (Meta)."""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger("dental.whatsapp")


async def send_text_message(to: str, body: str) -> None:
    """Envía un mensaje de texto al paciente a través del Graph API.

    No relanza la excepción: cualquier fallo de red/Meta se registra pero no
    debe tumbar la tarea en segundo plano que lo invoca.
    """
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": body},
    }
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                settings.whatsapp_messages_url,
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            logger.info("Mensaje enviado a %s (status %s).", to, resp.status_code)
    except httpx.HTTPStatusError as exc:
        logger.error(
            "Meta rechazó el mensaje a %s: %s -> %s",
            to,
            exc.response.status_code,
            exc.response.text,
        )
    except httpx.HTTPError as exc:
        logger.error("Error de red al enviar a %s: %s", to, exc)
