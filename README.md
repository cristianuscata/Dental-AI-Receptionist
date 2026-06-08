# 🦷 Dental AI Receptionist

Backend modular para un **bot de WhatsApp** de una clínica dental en Perú.
Construido con **Python + FastAPI**, orquesta **Claude 3.5 Sonnet** (Anthropic)
y opera bajo el modelo de **Coexistencia** de Meta (WhatsApp Cloud API), con
**handoff a humano** automático.

## Arquitectura

```
.
├── schema.sql                  # Aprovisiona PostgreSQL (user_sessions, appointments)
├── requirements.txt
├── .env.example
└── app/
    ├── main.py                 # FastAPI + lifespan (pool de DB)
    ├── config.py               # Settings tipados (pydantic-settings)
    ├── database.py             # Pool asyncpg + queries de alto nivel
    ├── models/
    │   └── webhook.py          # Esquemas Pydantic del webhook de Meta
    ├── routes/
    │   └── webhook.py          # GET (verificación) + POST (eventos)
    └── services/
        ├── whatsapp.py         # Envío de mensajes (Graph API, httpx)
        ├── anthropic_service.py# Prompt de sistema + llamada a Claude (httpx)
        └── conversation.py     # Orquestación, handoff y "Handoff Packet"
```

### Separación de responsabilidades
- **routes/** → solo HTTP: valida, encola en `BackgroundTasks`, responde 200.
- **services/** → lógica de negocio e integraciones externas.
- **models/** → contratos de datos (validación estricta con Pydantic).
- **database.py** → toda la persistencia (SQL centralizado).

## Flujos clave

### 1. Verificación del webhook (GET)
Meta envía `hub.mode`, `hub.verify_token`, `hub.challenge`. Si el token
coincide con `VERIFY_TOKEN`, se devuelve el `challenge` (200).

### 2. Mensaje entrante del paciente (POST · `messages`)
1. Respuesta **HTTP 200 inmediata** a Meta.
2. En segundo plano (`BackgroundTasks`): se guarda el mensaje, se llama a Claude
   con el historial de PostgreSQL y se responde por WhatsApp.

### 3. Coexistencia — respuesta manual de la recepcionista (`smb_message_echoes`)
Cuando el personal responde desde el móvil, Meta envía un **eco**. El servidor
fuerza la sesión a modo **`human`** y guarda el mensaje en el historial. El bot
deja de responder en esa conversación.

### 4. Handoff a humano (`<HANDOFF_TO_HUMAN>`)
Si Claude incluye el tag `<HANDOFF_TO_HUMAN>` en su respuesta:
- La sesión pasa a modo **`human`** en PostgreSQL.
- Se **remueve el tag** antes de enviar el texto al paciente.
- Se emite un **"Handoff Packet"** (log JSON) con el contexto para el personal.

> El bot nunca responde si la sesión está en modo `human`.

## Anti-timeout (clave del éxito)
Todos los POST usan **`BackgroundTasks`** de FastAPI: se devuelve `200` en
milisegundos y la IA "piensa" en segundo plano. Sin esto, Meta cancela la
petición por timeout y reenvía mensajes duplicados.

## Puesta en marcha

```bash
# 1. Entorno virtual + dependencias
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell
pip install -r requirements.txt

# 2. Base de datos
createdb dental_clinic
psql -d dental_clinic -f schema.sql

# 3. Configuración
copy .env.example .env            # y completa tus credenciales

# 4. Servidor
uvicorn app.main:app --reload --port 8000
```

Expón el puerto con un túnel (p.ej. `ngrok http 8000`) y registra
`https://<tu-dominio>/webhook` en el panel de Meta usando tu `VERIFY_TOKEN`.

## Variables de entorno
Ver [`.env.example`](./.env.example). Incluye credenciales de Meta, Anthropic,
la cadena de conexión a PostgreSQL y el nombre de la clínica.
