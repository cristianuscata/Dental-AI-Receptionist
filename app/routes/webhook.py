"""Rutas del webhook de WhatsApp (Meta).

  GET  /webhook  -> verificación del webhook (handshake con VERIFY_TOKEN).
  POST /webhook  -> recepción de eventos. Encola el trabajo pesado en
                    BackgroundTasks y responde 200 de inmediato a Meta.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.models.webhook import WhatsAppWebhook
from app.services import conversation

logger = logging.getLogger("dental.webhook")

router = APIRouter(tags=["whatsapp"])


@router.get("/webhook")
async def verify_webhook(request: Request) -> Response:
    """Handshake de verificación que Meta hace al registrar el webhook.

    Meta envía hub.mode, hub.verify_token y hub.challenge como query params.
    Si el token coincide, devolvemos el challenge en texto plano (200).
    """
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.verify_token:
        logger.info("Webhook verificado correctamente por Meta.")
        return PlainTextResponse(content=challenge or "", status_code=200)

    logger.warning("Verificación de webhook fallida (token inválido).")
    return PlainTextResponse(content="Forbidden", status_code=status.HTTP_403_FORBIDDEN)


@router.post("/webhook")
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> Response:
    """Recibe eventos de WhatsApp.

    Estrategia anti-timeout: validamos rápido, encolamos en BackgroundTasks y
    devolvemos 200 en milisegundos. Cualquier error de parsing se traga (200)
    para que Meta no reintente/inunde el webhook.
    """
    try:
        body = await request.json()
        payload = WhatsAppWebhook.model_validate(body)
    except Exception:  # noqa: BLE001
        logger.exception("Payload de webhook inválido o no parseable.")
        # Aun así 200: evitamos reintentos de Meta por un payload que no usamos.
        return Response(status_code=200)

    _dispatch(payload, background_tasks)
    return Response(status_code=200)


def _dispatch(payload: WhatsAppWebhook, background_tasks: BackgroundTasks) -> None:
    """Recorre el payload y encola tareas según el tipo de evento."""
    for entry in payload.entry:
        for change in entry.changes:
            value = change.value

            # Nombre de contacto (si Meta lo incluye) para enriquecer la sesión.
            contact_name = None
            if value.contacts:
                profile = value.contacts[0].profile
                contact_name = profile.name if profile else None

            # 1) Mensajes entrantes del paciente.
            for msg in value.messages:
                if msg.type == "text" and msg.text and msg.from_:
                    background_tasks.add_task(
                        conversation.handle_incoming_message,
                        msg.from_,
                        msg.text.body,
                        contact_name,
                    )
                else:
                    logger.info("Mensaje entrante ignorado (tipo=%s).", msg.type)

            # 2) Ecos de la recepcionista (Coexistencia · smb_message_echoes).
            for echo in value.message_echoes:
                if echo.type == "text" and echo.text and echo.to:
                    background_tasks.add_task(
                        conversation.handle_staff_echo,
                        echo.from_ or "",
                        echo.to,
                        echo.text.body,
                    )
                else:
                    logger.info("Eco ignorado (tipo=%s).", echo.type)
