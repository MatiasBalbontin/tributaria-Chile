"""Tests de integracion y regresion para Fase 5: SDK, API REST, Connector y Discovery."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _contains_numeric_value(obj: Any, expected: int | float) -> bool:
    """Verifica si un resultado numerico o estructura anidada contiene el valor esperado."""
    if isinstance(obj, bool):
        return False
    if isinstance(obj, (int, float)):
        return obj == expected
    if isinstance(obj, dict):
        return any(_contains_numeric_value(v, expected) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_contains_numeric_value(v, expected) for v in obj)
    return False


# ---------------------------------------------------------------------------
# 1. Discovery para Agentes IA (AGENTS.md y llms.txt)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("filename", ["AGENTS.md", "llms.txt"])
def test_discovery_files_exist_and_contain_key_references(filename: str) -> None:
    """AGENTS.md y llms.txt deben existir en REPO_ROOT y referenciar componentes clave."""
    target = REPO_ROOT / filename
    assert target.is_file(), f"Falta archivo de discovery: {target}"

    content = target.read_text(encoding="utf-8")
    assert content.strip(), f"{filename} no debe estar vacio"

    for keyword in ("TaxMCPServer", "rules/", "temporal/", "taxbench-cl"):
        assert keyword in content, f"{filename} debe referenciar '{keyword}'"


# ---------------------------------------------------------------------------
# 2. SDK: integrations.sdk.tributaria_client.TributariaClient
# ---------------------------------------------------------------------------


def test_sdk_buscar_normativa() -> None:
    """TributariaClient.buscar_normativa debe retornar una lista no vacia."""
    from integrations.sdk.tributaria_client import TributariaClient

    client = TributariaClient()
    results = client.buscar_normativa("credito fiscal IVA")

    assert isinstance(results, list)
    assert len(results) > 0


def test_sdk_consultar_vigencia() -> None:
    """TributariaClient.consultar_vigencia debe retornar un diccionario valido."""
    from integrations.sdk.tributaria_client import TributariaClient

    client = TributariaClient()
    result = client.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-12-13")

    assert isinstance(result, dict)
    assert len(result) > 0


def test_sdk_calcular_idpc_14d3() -> None:
    """TributariaClient.calcular_idpc(10_000_000, '14D3', 2025) debe retornar 1_250_000."""
    from integrations.sdk.tributaria_client import TributariaClient

    client = TributariaClient()
    result = client.calcular_idpc(10_000_000, "14D3", 2025)

    assert _contains_numeric_value(result, 1_250_000), (
        f"Se esperaba 1_250_000 para regimen 14D3 en 2025, obtenido: {result!r}"
    )


def test_sdk_calcular_iva() -> None:
    """TributariaClient.calcular_iva(1_900_000, 1_000_000) debe retornar 900_000."""
    from integrations.sdk.tributaria_client import TributariaClient

    client = TributariaClient()
    result = client.calcular_iva(1_900_000, 1_000_000)

    assert _contains_numeric_value(result, 900_000), (
        f"Se esperaba 900_000 de IVA neto, obtenido: {result!r}"
    )


def test_sdk_responder_consulta_with_disclaimer() -> None:
    """TributariaClient.responder_consulta debe retornar respuesta estructurada con disclaimer."""
    from integrations.sdk.tributaria_client import TributariaClient

    client = TributariaClient()
    response = client.responder_consulta("devolucion IVA activo fijo")

    assert isinstance(response, dict)
    assert len(response) > 0
    disclaimer = response.get("disclaimer") or response.get("aviso_legal") or ""
    assert isinstance(disclaimer, str) and len(disclaimer.strip()) > 0, (
        f"La respuesta debe incluir disclaimer no vacio: {response!r}"
    )


# ---------------------------------------------------------------------------
# 3. API REST: integrations.api.app.TaxAPIApp
# ---------------------------------------------------------------------------


def test_api_health_endpoint() -> None:
    """GET /health debe retornar (200, {'status': 'ok', ...})."""
    from integrations.api.app import TaxAPIApp

    app = TaxAPIApp()
    status_code, body = app.handle_request("GET", "/health")

    assert status_code == 200
    assert isinstance(body, dict)
    assert body.get("status") == "ok"


def test_api_calcular_idpc_14a() -> None:
    """POST /calcular/idpc para regimen 14A debe retornar 200 con 2_700_000."""
    from integrations.api.app import TaxAPIApp

    app = TaxAPIApp()
    payload = {
        "renta_liquida_imponible": 10_000_000,
        "regimen": "14A",
        "anio_comercial": 2025,
    }
    status_code, body = app.handle_request("POST", "/calcular/idpc", payload)

    assert status_code == 200
    assert isinstance(body, dict)
    assert _contains_numeric_value(body, 2_700_000), (
        f"Se esperaba 2_700_000 en la respuesta de /calcular/idpc, obtenido: {body!r}"
    )


# ---------------------------------------------------------------------------
# 4. Connector Contribuyente: integrations.contribuyente.connector
# ---------------------------------------------------------------------------


def test_validar_rut_chileno_modulo_11() -> None:
    """Valida RUTs chilenos con algoritmo Modulo 11, incluyendo digito verificador K."""
    from integrations.contribuyente.connector import validar_rut_chileno

    # 76.123.456 -> suma ponderada = 110 -> 110 % 11 = 0 -> DV esperado es '0', no 'K'
    assert validar_rut_chileno("76.123.456-K") is False
    assert validar_rut_chileno("76.123.456-0") is True

    # 76.123.451 -> suma ponderada = 100 -> 100 % 11 = 1 -> DV esperado es 'K'
    assert validar_rut_chileno("76.123.451-K") is True
    assert validar_rut_chileno("11.111.111-1") is True

    # RUTs invalidos por DV o formato
    assert validar_rut_chileno("11.111.111-2") is False
    assert validar_rut_chileno("76.123.456-9") is False
    assert validar_rut_chileno("") is False
    assert validar_rut_chileno("abc-k") is False


def _find_human_approved_method(session: Any) -> Any:
    """Localiza el metodo de ContribuyenteSession que exige human_approved."""
    preferred_names = (
        "ejecutar_accion",
        "ejecutar_operacion",
        "enviar_declaracion",
        "realizar_operacion",
        "execute_action",
        "submit_action",
        "submit",
    )
    for name in preferred_names:
        method = getattr(session, name, None)
        if callable(method) and "human_approved" in inspect.signature(method).parameters:
            return method

    for name, method in inspect.getmembers(session, predicate=callable):
        if name.startswith("_"):
            continue
        if "human_approved" in inspect.signature(method).parameters:
            return method

    raise AssertionError(
        "ContribuyenteSession debe exponer un metodo con parametro 'human_approved'"
    )


def _invoke_with_human_approved(method: Any, human_approved: bool) -> Any:
    """Invoca un metodo con human_approved completando argumentos posicionales requeridos."""
    sig = inspect.signature(method)
    args: list[Any] = []
    for param_name, param in sig.parameters.items():
        if param_name == "human_approved":
            continue
        if param.default is inspect.Parameter.empty and param.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            if "payload" in param_name or "data" in param_name or "datos" in param_name:
                args.append({"periodo": "2025-12"})
            else:
                args.append("consulta_f29")
    return method(*args, human_approved=human_approved)


def test_contribuyente_session_isolation() -> None:
    """ContribuyenteSession debe aislar datos y audit_log por RUT."""
    from integrations.contribuyente.connector import ContribuyenteSession

    session_a = ContribuyenteSession("76.123.456-0", scopes=("read", "write"))
    session_b = ContribuyenteSession("11.111.111-1")

    assert session_a.rut != session_b.rut
    assert isinstance(session_a.audit_log, (list, tuple))
    assert isinstance(session_b.audit_log, (list, tuple))
    assert session_a.audit_log is not session_b.audit_log

    initial_b_len = len(session_b.audit_log)
    method_a = _find_human_approved_method(session_a)
    _invoke_with_human_approved(method_a, human_approved=True)

    assert len(session_a.audit_log) > initial_b_len
    assert len(session_b.audit_log) == initial_b_len


def test_contribuyente_session_human_approval_required() -> None:
    """Debe lanzar HumanApprovalRequiredError si human_approved=False y registrar audit_log si True."""
    from integrations.contribuyente.connector import (
        ContribuyenteSession,
        HumanApprovalRequiredError,
    )

    session = ContribuyenteSession("76.123.456-0", scopes=("read", "write"))
    method = _find_human_approved_method(session)

    with pytest.raises(HumanApprovalRequiredError):
        _invoke_with_human_approved(method, human_approved=False)

    initial_log_len = len(session.audit_log)
    result = _invoke_with_human_approved(method, human_approved=True)

    assert result is not None
    assert len(session.audit_log) > initial_log_len
