-- ============================================================================
--  schema.sql — Aprovisionamiento de la base de datos PostgreSQL local
--  Bot de WhatsApp · Clínica Dental (Perú)
--
--  Uso:
--    createdb dental_clinic
--    psql -d dental_clinic -f schema.sql
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Tipo enumerado para el modo conversacional de la sesión.
--   'ai'    -> el bot (Claude) responde automáticamente.
--   'human' -> la recepcionista tomó el control (handoff / coexistencia).
-- ----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'conversation_mode') THEN
        CREATE TYPE conversation_mode AS ENUM ('ai', 'human');
    END IF;
END$$;

-- ----------------------------------------------------------------------------
-- Tabla: user_sessions
--   Una fila por número de teléfono (paciente). Mantiene el historial
--   conversacional completo en JSONB y el modo actual de la conversación.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_sessions (
    id               BIGSERIAL PRIMARY KEY,
    phone_number     TEXT NOT NULL UNIQUE,
    -- Historial acumulado: [{ "role": "user|assistant", "content": "..." }, ...]
    message_history  JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- Modo conversacional; por defecto 'ai'.
    mode             conversation_mode NOT NULL DEFAULT 'ai',
    contact_name     TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_phone ON user_sessions (phone_number);

-- ----------------------------------------------------------------------------
-- Tabla: appointments
--   Almacenamiento persistente de las citas dentales.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS appointments (
    id                   BIGSERIAL PRIMARY KEY,
    phone_number         TEXT NOT NULL,
    patient_name         TEXT,
    service              TEXT,                         -- p.ej. "Limpieza", "Ortodoncia"
    appointment_datetime TIMESTAMPTZ,                  -- fecha y hora de la cita
    status               TEXT NOT NULL DEFAULT 'pending', -- pending | confirmed | cancelled | completed
    notes                TEXT,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_appointment_session
        FOREIGN KEY (phone_number)
        REFERENCES user_sessions (phone_number)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_appointments_phone    ON appointments (phone_number);
CREATE INDEX IF NOT EXISTS idx_appointments_datetime ON appointments (appointment_datetime);

-- ----------------------------------------------------------------------------
-- Trigger genérico para mantener updated_at al día.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_user_sessions_updated_at ON user_sessions;
CREATE TRIGGER trg_user_sessions_updated_at
    BEFORE UPDATE ON user_sessions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_appointments_updated_at ON appointments;
CREATE TRIGGER trg_appointments_updated_at
    BEFORE UPDATE ON appointments
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
