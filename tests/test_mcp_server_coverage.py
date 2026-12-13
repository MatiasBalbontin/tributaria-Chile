"""Pruebas de cobertura integral para las 11 herramientas y protocolo JSON-RPC del servidor MCP."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from config.settings import OperationalSettings, Settings

_SERVER_PATH = Path(__file__).resolve().parent.parent / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_cov_mod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer


def _make_server() -> TaxMCPServer:
    base = Settings.from_repo_root()
    settings = Settings(
        paths=base.paths,
        operational=OperationalSettings(rate_limit_max_requests=5000, log_level="ERROR"),
    )
    return TaxMCPServer(settings=settings)


def test_mcp_all_11_tools_and_branches() -> None:
    """Ejercita todas las herramientas MCP y sus ramas principales."""
    srv = _make_server()

    # 1. buscar_normativa con filtro tributo
    r1 = srv.call_tool("buscar_normativa", {"query": "credito fiscal", "tributo": "iva", "top_k": 3})
    assert not r1["isError"]

    # 2. obtener_articulo existente y no existente
    r2_ok = srv.call_tool(
        "obtener_articulo",
        {"norma_id": "dl-825-ley-impuesto-ventas-servicios", "articulo": "27 bis"},
    )
    assert not r2_ok["isError"]
    assert r2_ok["structuredContent"]["encontrado"] is True

    r2_miss = srv.call_tool("obtener_articulo", {"norma_id": "dl-999-inexistente", "articulo": "999"})
    assert not r2_miss["isError"]
    assert r2_miss["structuredContent"]["encontrado"] is False

    # 3. consultar_vigencia sin articulo y con articulo
    r3_norma = srv.call_tool("consultar_vigencia", {"norma_id": "dl-824-ley-impuesto-renta", "fecha": "2026-12-13"})
    assert not r3_norma["isError"]
    assert r3_norma["structuredContent"]["vigente"] is True

    r3_art = srv.call_tool(
        "consultar_vigencia",
        {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14", "fecha": "2026-12-13"},
    )
    assert not r3_art["isError"]

    # 4. buscar_oficios_sii con y sin anio
    r4 = srv.call_tool("buscar_oficios_sii", {"query": "pro pyme", "anio": 2025})
    assert not r4["isError"]
    r4b = srv.call_tool("buscar_oficios_sii", {"query": "sociedades profesionales"})
    assert not r4b["isError"]

    # 5. buscar_jurisprudencia con y sin materia
    r5 = srv.call_tool("buscar_jurisprudencia", {"query": "iva credito", "materia": "iva"})
    assert not r5["isError"]

    # 6. calcular_impuesto para todos los tipos soportados + no soportado
    for tipo in ("iva", "idpc_general", "idpc_propyme", "impuesto_adicional", "ppm", "igc", "segunda_categoria"):
        rc = srv.call_tool("calcular_impuesto", {"tipo_impuesto": tipo, "monto_clp": 5_000_000, "anio_comercial": 2026})
        assert not rc["isError"]
        assert rc["structuredContent"]["impuesto_determinado_clp"] >= 0

    r_unsup = srv.call_tool("calcular_impuesto", {"tipo_impuesto": "timbres_desconocido", "monto_clp": 1000})
    assert r_unsup["isError"] is True

    # 7. comparar_regimenes
    r7 = srv.call_tool("comparar_regimenes", {"utilidad_clp": 40_000_000, "ingresos_anuales_uf": 15_000, "anio_comercial": 2026})
    assert not r7["isError"]

    # 8. analizar_cumplimiento
    r8 = srv.call_tool("analizar_cumplimiento", {"escenario": "contribuyente declara F29 IVA mensual", "fecha_aplicacion": "2026-12-13"})
    assert not r8["isError"]

    # 9. verificar_cita
    r9 = srv.call_tool("verificar_cita", {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14", "fecha_aplicacion": "2026-12-13"})
    assert not r9["isError"]

    # 10. obtener_calendario (anio actual y pasado)
    r10a = srv.call_tool("obtener_calendario", {"anio": 2026, "mes": 4})
    assert not r10a["isError"]
    r10b = srv.call_tool("obtener_calendario", {"anio": 2024})
    assert not r10b["isError"]

    # 11. detectar_cambios
    r11 = srv.call_tool("detectar_cambios", {"desde": "2026-01-01"})
    assert not r11["isError"]


def test_mcp_jsonrpc_protocol_methods_and_errors() -> None:
    """Ejercita initialize, ping, tools/list, tools/call y errores de protocolo JSON-RPC."""
    srv = _make_server()

    init_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == srv.SERVER_NAME

    ping_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert ping_resp["result"] == {}

    notif_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "notifications/initialized"})
    assert notif_resp["result"] == {}

    list_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
    assert len(list_resp["result"]["tools"]) == 11

    bad_req = srv.handle_jsonrpc({"jsonrpc": "1.0", "id": 5, "method": "ping"})
    assert bad_req["error"]["code"] == -32600

    unknown_method = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 6, "method": "foo/bar"})
    assert unknown_method["error"]["code"] == -32601

    missing_name = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {}})
    assert missing_name["error"]["code"] == -32602

    bad_args = srv.handle_jsonrpc(
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "ping", "arguments": "nope"}}
    )
    assert bad_args["error"]["code"] == -32602

    unknown_tool_rpc = srv.handle_jsonrpc(
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "no_existe", "arguments": {}}}
    )
    assert unknown_tool_rpc["error"]["code"] == -32602

    unknown_tool_direct = srv.call_tool("no_existe", {})
    assert unknown_tool_direct["isError"] is True
    assert srv.call_tool("obtener_calendario", "bad_args")["isError"] is True  # type: ignore[arg-type]
