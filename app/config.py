"""Configuración central de la aplicación.

Carga las variables de entorno (vía python-dotenv / pydantic-settings) y las
expone como un objeto `settings` tipado y validado. Importar desde aquí evita
leer os.environ disperso por el código.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- WhatsApp Cloud API (Meta) ---
    verify_token: str
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_api_version: str = "v21.0"

    # --- Anthropic ---
    anthropic_api_key: str
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    # --- PostgreSQL ---
    database_url: str

    # --- Negocio ---
    clinic_name: str = "Clínica Dental"

    @property
    def whatsapp_messages_url(self) -> str:
        return (
            f"https://graph.facebook.com/{self.whatsapp_api_version}"
            f"/{self.whatsapp_phone_number_id}/messages"
        )


@lru_cache
def get_settings() -> Settings:
    """Devuelve una instancia singleton de Settings (cacheada)."""
    return Settings()


settings = get_settings()
