"""Esquemas Pydantic para los webhooks de WhatsApp Cloud API (Meta).

Modelamos los dos tipos de evento relevantes para el modelo de Coexistencia:

1. `messages`            -> mensajes entrantes del paciente.
2. `smb_message_echoes` -> "eco" de los mensajes que la recepcionista envía
                           manualmente desde la app móvil de WhatsApp Business.

Los modelos son deliberadamente tolerantes (campos opcionales + extra="ignore")
porque Meta envía muchos tipos de evento (status, reactions, etc.) que no nos
interesan; queremos validar lo que usamos sin romper ante lo que ignoramos.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")


# --- Sub-objetos de un mensaje ---------------------------------------------
class TextBody(_Lenient):
    body: str


class Contact(_Lenient):
    class _Profile(_Lenient):
        name: Optional[str] = None

    wa_id: Optional[str] = None
    profile: Optional[_Profile] = None


class Message(_Lenient):
    """Mensaje entrante del paciente (field == 'messages')."""

    id: Optional[str] = None
    from_: Optional[str] = Field(default=None, alias="from")
    timestamp: Optional[str] = None
    type: Optional[str] = None
    text: Optional[TextBody] = None


class MessageEcho(_Lenient):
    """Eco de un mensaje saliente (field == 'smb_message_echoes').

    En Coexistencia, `from` es el número del negocio y `to` el del paciente.
    """

    id: Optional[str] = None
    from_: Optional[str] = Field(default=None, alias="from")
    to: Optional[str] = None
    timestamp: Optional[str] = None
    type: Optional[str] = None
    text: Optional[TextBody] = None


class Metadata(_Lenient):
    display_phone_number: Optional[str] = None
    phone_number_id: Optional[str] = None


class ChangeValue(_Lenient):
    messaging_product: Optional[str] = None
    metadata: Optional[Metadata] = None
    contacts: list[Contact] = Field(default_factory=list)
    # Mensajes entrantes del paciente.
    messages: list[Message] = Field(default_factory=list)
    # Ecos salientes de la recepcionista (Coexistencia).
    message_echoes: list[MessageEcho] = Field(default_factory=list)


class Change(_Lenient):
    field: Optional[str] = None
    value: ChangeValue


class Entry(_Lenient):
    id: Optional[str] = None
    changes: list[Change] = Field(default_factory=list)


class WhatsAppWebhook(_Lenient):
    """Payload raíz del webhook POST de Meta."""

    object: Literal["whatsapp_business_account"]
    entry: list[Entry] = Field(default_factory=list)
