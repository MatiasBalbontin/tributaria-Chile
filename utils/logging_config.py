"""Configuración de logging estructurado en JSON para tributaria-Chile."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Optional

_SAFE_EXTRA_KEYS = (
    "tool",
    "method",
    "request_id",
    "status",
    "duration_ms",
    "error_code",
    "error_type",
    "norma_id",
    "anio",
    "cache_hit",
    "query_len",
    "session_id",
)


class JsonFormatter(logging.Formatter):
    """Formateador JSON de una línea que excluye contenido sensible de consultas."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in _SAFE_EXTRA_KEYS:
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def get_json_logger(
    name: str,
    level: Optional[str] = None,
) -> logging.Logger:
    """Retorna un logger configurado con salida JSON estructurada en stderr."""
    logger = logging.getLogger(name)
    target_level = (level or "INFO").upper()
    logger.setLevel(getattr(logging, target_level, logging.INFO))

    if not any(isinstance(getattr(h, "formatter", None), JsonFormatter) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.propagate = False
    return logger
