"""Pruebas de seguridad para el servidor MCP (Tarea 1)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from config.settings import OperationalSettings, Settings
from utils.exceptions import AccesoRutaDenegadoError, ParametroInvalidoError

_SERVER_PATH = Path(__file__).resolve().parent.parent / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_sec_mod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer
_invoke_rule = _SERVER_MOD._invoke_rule


@pytest.mark.parametrize(
    "malicious_path",
    [
        "../../etc/passwd",
        "~/.ssh/id_rsa",
        "normativa/../../SECRET.txt",
        "/etc/passwd",
        "scripts/build_indices.py",
        "normativa/ok\x00.txt",
    ],
)
def test_path_traversal_and_whitelist_rejected(malicious_path: str) -> None:
    """Rechaza path traversal, rutas home, absolutas externas y directorios fuera de whitelist."""
    server = TaxMCPServer()
    with pytest.raises(AccesoRutaDenegadoError) as exc_info:
        server._resolve_safe_path(malicious_path)
    assert exc_info.value.jsonrpc_code == -32602


def test_module_injection_rejected() -> None:
    """_invoke_rule rechaza módulos fuera de la whitelist estática con -32602."""
    with pytest.raises(ParametroInvalidoError) as exc_info:
        _invoke_rule("os", ("system",), {"command": "echo pwned"})
    assert exc_info.value.jsonrpc_code == -32602

    with pytest.raises(ParametroInvalidoError) as exc_info2:
        _invoke_rule("subprocess", ("run",), {"args": ["id"]})
    assert exc_info2.value.jsonrpc_code == -32602


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("obtener_articulo", {"norma_id": "../../etc/passwd", "articulo": "1"}),
        ("obtener_articulo", {"norma_id": "dl-824", "articulo": "1; rm -rf /"}),
        ("buscar_normativa", {"query": 12345}),
        ("buscar_normativa", {"query": "iva", "top_k": True}),
        ("buscar_normativa", {"query": "iva", "top_k": 999}),
        ("calcular_impuesto", {"tipo_impuesto": "iva", "monto_clp": float("nan")}),
        ("calcular_impuesto", {"tipo_impuesto": "iva", "monto_clp": "cien"}),
        ("calcular_impuesto", {"tipo_impuesto": "iva", "monto_clp": -10}),
        ("comparar_regimenes", {"utilidad_clp": 1000, "anio_comercial": False}),
        ("obtener_calendario", {"anio": 1800, "mes": 13}),
        ("consultar_vigencia", {"norma_id": "dl-824", "fecha": "2026/12/13"}),
    ],
)
def test_maltyped_and_invalid_parameters_return_32602(
    tool_name: str, arguments: dict
) -> None:
    """Todos los parámetros mal tipados o fuera de rango retornan código JSON-RPC -32602."""
    server = TaxMCPServer()
    resp = server.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
    )
    assert "error" in resp
    assert resp["error"]["code"] == -32602


def test_rate_limiting_per_session() -> None:
    """Rate limiting por sesión bloquea ráfagas excedidas con código -32029."""
    base = Settings.from_repo_root()
    strict_settings = Settings(
        paths=base.paths,
        operational=OperationalSettings(
            rate_limit_max_requests=2,
            rate_limit_window_seconds=60.0,
        ),
    )
    server = TaxMCPServer(settings=strict_settings)
    req = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    assert "result" in server.handle_jsonrpc(req, session_id="s1")
    assert "result" in server.handle_jsonrpc(req, session_id="s1")
    blocked = server.handle_jsonrpc(req, session_id="s1")
    assert blocked["error"]["code"] == -32029
    # Otra sesión independiente sigue operando
    assert "result" in server.handle_jsonrpc(req, session_id="s2")


def test_server_closes_on_unrecoverable_state() -> None:
    """Ante estado no recuperable el servidor se cierra y rechaza llamadas sin filtrar datos."""
    server = TaxMCPServer()
    server.close("test_fatal")
    resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp["error"]["code"] == -32000
    tool_res = server.call_tool("obtener_calendario", {})
    assert tool_res["isError"] is True
    assert tool_res["structuredContent"]["error_code"] == -32000
