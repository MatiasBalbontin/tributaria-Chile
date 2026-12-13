"""Pruebas unitarias para excepciones tipadas, validación de fechas y logging JSON."""

from __future__ import annotations

import importlib.util
import json
import logging
from pathlib import Path

import pytest

from rules.cumplimiento.calculadora_cumplimiento import (
    calcular_prescripcion,
    calcular_reajuste_interes_ct,
)
from rules.iva.calculadora_iva import calcular_iva_mensual, evaluar_devolucion_art27bis
from rules.renta.calculadora_renta import calcular_idpc, comparar_regimenes
from temporal.engine import TemporalEngine
from utils.exceptions import (
    AccesoRutaDenegadoError,
    CorpusInconsistenteError,
    FechaInvalidaError,
    NormaNotFoundError,
    ParametroInvalidoError,
    PeriodoSinTasaError,
    RateLimitExceededError,
    RegimenInvalidoError,
    TributariaChileError,
    validate_iso_date,
)
from utils.logging_config import JsonFormatter, get_json_logger

_SERVER_PATH = Path(__file__).resolve().parent.parent / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_exc_mod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer


def test_every_typed_exception_can_be_raised_and_serialized() -> None:
    """Cada excepción tipada hereda de TributariaChileError y serializa a JSON-RPC."""
    cases = [
        (ParametroInvalidoError("param inválido"), -32602),
        (FechaInvalidaError("fecha inválida"), -32602),
        (RegimenInvalidoError("régimen inválido"), -32602),
        (AccesoRutaDenegadoError("ruta denegada"), -32602),
        (NormaNotFoundError("norma no existe"), -32001),
        (PeriodoSinTasaError("sin tasa"), -32002),
        (CorpusInconsistenteError("corpus corrupto"), -32003),
        (RateLimitExceededError("rate limit"), -32029),
    ]
    for exc, expected_code in cases:
        with pytest.raises(TributariaChileError):
            raise exc
        rpc = exc.to_jsonrpc_error()
        assert rpc["code"] == expected_code
        assert exc.message in rpc["message"]


def test_validate_iso_date_and_temporal_engine_errors(tmp_path: Path) -> None:
    """Valida fechas ISO estrictas y excepciones de TemporalEngine."""
    assert validate_iso_date("2026-12-13").isoformat() == "2026-12-13"

    for bad_date in ("13-12-2026", "2026/12/13", "2026-13-01", "2026-1-1", 20261213):
        with pytest.raises(FechaInvalidaError):
            validate_iso_date(bad_date)

    engine = TemporalEngine()
    with pytest.raises(FechaInvalidaError):
        engine.consultar_vigencia("dl-824-ley-impuesto-renta", "13/12/2026")
    with pytest.raises(ParametroInvalidoError):
        engine.consultar_vigencia("", "2026-12-13")
    with pytest.raises(RegimenInvalidoError):
        engine.obtener_tasa_idpc("REGIMEN_INEXISTENTE", 2026)
    with pytest.raises(PeriodoSinTasaError):
        engine.obtener_tasa_idpc("14D3", 1990)

    bad_engine = TemporalEngine(vigencias_path=tmp_path / "no_existe.json")
    with pytest.raises(CorpusInconsistenteError):
        bad_engine.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-12-13")


def test_rules_raise_typed_exceptions() -> None:
    """Las calculadoras deterministas lanzan excepciones tipadas."""
    with pytest.raises(RegimenInvalidoError):
        calcular_idpc(1_000_000, "INVALIDO", 2026)
    with pytest.raises(PeriodoSinTasaError):
        calcular_idpc(1_000_000, "14D3", 1980)
    with pytest.raises(ParametroInvalidoError):
        comparar_regimenes(-10.0, 1_000_000, 2026)
    with pytest.raises(ParametroInvalidoError):
        calcular_iva_mensual(-1, 0)
    with pytest.raises(ParametroInvalidoError):
        evaluar_devolucion_art27bis(-1, True, 100)
    with pytest.raises(ParametroInvalidoError):
        calcular_prescripcion(1800, True)
    with pytest.raises(ParametroInvalidoError):
        calcular_reajuste_interes_ct(-5, 1)


def test_mcp_jsonrpc_maps_fecha_invalida_to_32602() -> None:
    """handle_jsonrpc mapea FechaInvalidaError a código JSON-RPC -32602."""
    server = TaxMCPServer()
    resp = server.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "consultar_vigencia",
                "arguments": {"norma_id": "dl-824-ley-impuesto-renta", "fecha": "28/11/2026"},
            },
        }
    )
    assert "error" in resp
    assert resp["error"]["code"] == -32602


def test_json_logger_excludes_user_query_content() -> None:
    """JsonFormatter emite JSON válido y no incluye texto de consulta si solo se pasan metadatos."""
    logger = get_json_logger("test.privacy.logger", level="INFO")
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test.privacy.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="tool_call_completed",
        args=(),
        exc_info=None,
    )
    record.tool = "buscar_normativa"
    record.duration_ms = 1.23
    record.status = "ok"
    formatted = formatter.format(record)
    parsed = json.loads(formatted)
    assert parsed["tool"] == "buscar_normativa"
    assert parsed["status"] == "ok"
    assert parsed["duration_ms"] == 1.23
    assert "query" not in parsed
    assert logger.level == logging.INFO
