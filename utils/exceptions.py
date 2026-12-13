"""Jerarquía de excepciones tipadas y mapeo JSON-RPC 2.0 para tributaria-Chile.

Tabla de mapeo de excepciones a códigos JSON-RPC 2.0:
| Excepción | Código JSON-RPC | Significado |
| :--- | :--- | :--- |
| `ParametroInvalidoError` | -32602 | Parámetro faltante, mal tipado o fuera de rango |
| `FechaInvalidaError` | -32602 | Fecha no cumple formato ISO `YYYY-MM-DD` |
| `RegimenInvalidoError` | -32602 | Régimen tributario no soportado o desconocido |
| `AccesoRutaDenegadoError` | -32602 | Ruta fuera de directorios permitidos / path traversal |
| `NormaNotFoundError` | -32001 | Norma o artículo no encontrado en el corpus |
| `PeriodoSinTasaError` | -32002 | No existe tasa parametrizada para el período consultado |
| `CorpusInconsistenteError` | -32003 | Datos del corpus o índices corruptos/inconsistentes |
| `RateLimitExceededError` | -32029 | Límite de tasa por sesión excedido |
| `TributariaChileError` | -32603 | Error interno controlado de dominio |
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TributariaChileError(Exception):
    """Excepción base de dominio para tributaria-Chile."""

    jsonrpc_code: int = -32603

    def __init__(
        self,
        message: str,
        *,
        code: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.jsonrpc_code = code
        self.details = details or {}

    def to_jsonrpc_error(self) -> dict[str, Any]:
        """Serializa la excepción al formato de error JSON-RPC 2.0."""
        payload: dict[str, Any] = {
            "code": self.jsonrpc_code,
            "message": self.message,
        }
        if self.details:
            payload["data"] = self.details
        return payload


class ParametroInvalidoError(TributariaChileError, ValueError):
    """Parámetro de entrada inválido, mal tipado o fuera de rango."""

    jsonrpc_code: int = -32602


class FechaInvalidaError(ParametroInvalidoError):
    """Fecha proporcionada no cumple el formato ISO 8601 (YYYY-MM-DD)."""

    jsonrpc_code: int = -32602


class RegimenInvalidoError(ParametroInvalidoError):
    """Régimen tributario no reconocido o no parametrizado."""

    jsonrpc_code: int = -32602


class AccesoRutaDenegadoError(ParametroInvalidoError):
    """Intento de acceso a ruta fuera de la whitelist permitida."""

    jsonrpc_code: int = -32602


class NormaNotFoundError(TributariaChileError):
    """Norma o artículo solicitado no existe en el corpus o registro."""

    jsonrpc_code: int = -32001


class PeriodoSinTasaError(TributariaChileError, ValueError):
    """No existe tasa tributaria parametrizada para el período/año solicitado."""

    jsonrpc_code: int = -32002


class CorpusInconsistenteError(TributariaChileError):
    """Inconsistencia o corrupción detectada en archivos del corpus o índices."""

    jsonrpc_code: int = -32003


class RateLimitExceededError(TributariaChileError):
    """Se superó el límite de solicitudes permitido para la sesión."""

    jsonrpc_code: int = -32029


def validate_iso_date(value: Any, field_name: str = "fecha") -> date:
    """Valida que `value` sea un string ISO `YYYY-MM-DD` válido y retorna `datetime.date`."""
    if not isinstance(value, str):
        raise FechaInvalidaError(
            f"Formato de fecha ISO inválido para '{field_name}': se esperaba str YYYY-MM-DD, recibido {type(value).__name__}.",
            details={"field": field_name},
        )
    cleaned = value.strip()
    if not _ISO_DATE_RE.match(cleaned):
        raise FechaInvalidaError(
            f"Formato de fecha ISO inválido para '{field_name}': '{value}'. Esperado YYYY-MM-DD.",
            details={"field": field_name, "received": value},
        )
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise FechaInvalidaError(
            f"Fecha calendario inválida para '{field_name}': '{value}'.",
            details={"field": field_name, "received": value},
        ) from exc
