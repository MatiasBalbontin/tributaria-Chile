"""
tests/test_fase4_calculators_bench.py
Suite de pruebas unitarias y de integración para Fase 4:
1. Calculadoras deterministas en rules/iva/, rules/renta/ y rules/cumplimiento/.
2. Benchmark TaxBench-CL en benchmarks/taxbench-cl/runner.py.
3. Herramientas deterministas en TaxMCPServer (integrations/mcp-server/server.py).
"""

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from rules.cumplimiento.calculadora_cumplimiento import (  # noqa: E402
    calcular_prescripcion,
    calcular_reajuste_interes_ct,
)
from rules.iva.calculadora_iva import (  # noqa: E402
    calcular_iva_mensual,
    evaluar_devolucion_art27bis,
)
from rules.renta.calculadora_renta import (  # noqa: E402
    calcular_gastos_rechazados,
    calcular_idpc,
    calcular_ppm,
    comparar_regimenes,
)

REQUIRED_AUDIT_KEYS = {
    "resultado",
    "formula",
    "datos_utilizados",
    "version_regla",
    "supuestos",
    "respaldo_legal",
}


def _load_module(module_name: str, file_path: Path) -> Any:
    """Carga un módulo Python desde una ruta arbitraria (soporta guiones en carpetas)."""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    assert spec is not None and spec.loader is not None, f"No se pudo cargar {file_path}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_audit_schema(payload: dict[str, Any]) -> None:
    """Verifica que todo resultado de calculadora incluya los campos de auditoría exigidos."""
    assert REQUIRED_AUDIT_KEYS.issubset(payload.keys())
    assert isinstance(payload["resultado"], dict)
    assert isinstance(payload["formula"], str) and payload["formula"].strip()
    assert isinstance(payload["datos_utilizados"], dict)
    assert isinstance(payload["version_regla"], str) and payload["version_regla"].strip()
    assert isinstance(payload["supuestos"], list) and len(payload["supuestos"]) > 0
    assert isinstance(payload["respaldo_legal"], str) and payload["respaldo_legal"].strip()


# =============================================================================
# 1. Calculadoras Deterministas (IVA, Renta, Cumplimiento)
# =============================================================================


def test_calcular_iva_mensual_iva_a_pagar_y_remanente_utm():
    # Caso 1: Débito > Crédito + Remanente => IVA a pagar
    res_pagar = calcular_iva_mensual(
        debito_fiscal=1_900_000.0,
        credito_fiscal=1_000_000.0,
        remanente_anterior_utm=0.0,
        valor_utm=68_000.0,
    )
    _assert_audit_schema(res_pagar)
    out_pagar = res_pagar["resultado"]
    assert out_pagar["estado"] == "IVA_A_PAGAR"
    assert out_pagar["iva_a_pagar_clp"] == 900_000.0
    assert out_pagar["iva_a_pagar_utm"] == pytest.approx(900_000.0 / 68_000.0, abs=1e-4)
    assert out_pagar["remanente_siguiente_clp"] == 0.0
    assert out_pagar["remanente_siguiente_utm"] == 0.0

    # Caso 2: Débito <= Crédito + Remanente => Remanente en UTM
    res_rem = calcular_iva_mensual(
        debito_fiscal=500_000.0,
        credito_fiscal=1_000_000.0,
        remanente_anterior_utm=2.0,
        valor_utm=68_000.0,
    )
    _assert_audit_schema(res_rem)
    out_rem = res_rem["resultado"]
    assert out_rem["estado"] == "REMANENTE_CREDITO_FISCAL"
    assert out_rem["remanente_anterior_clp"] == 136_000.0
    assert out_rem["credito_fiscal_total_clp"] == 1_136_000.0
    assert out_rem["iva_a_pagar_clp"] == 0.0
    assert out_rem["remanente_siguiente_clp"] == 636_000.0
    assert out_rem["remanente_siguiente_utm"] == pytest.approx(636_000.0 / 68_000.0, abs=1e-4)

    with pytest.raises(ValueError):
        calcular_iva_mensual(debito_fiscal=-1.0, credito_fiscal=0.0)


def test_evaluar_devolucion_art27bis_periodos():
    # 1 período consecutivo -> False
    res_1p = evaluar_devolucion_art27bis(
        periodos_consecutivos_remanente=1,
        origen_activo_fijo=True,
        remanente_activo_fijo=5_000_000.0,
    )
    _assert_audit_schema(res_1p)
    assert res_1p["resultado"]["procede_devolucion"] is False
    assert res_1p["resultado"]["monto_devolucion_elegible"] == 0.0

    # 2 períodos consecutivos -> True
    res_2p = evaluar_devolucion_art27bis(
        periodos_consecutivos_remanente=2,
        origen_activo_fijo=True,
        remanente_activo_fijo=5_000_000.0,
    )
    _assert_audit_schema(res_2p)
    assert res_2p["resultado"]["procede_devolucion"] is True
    assert res_2p["resultado"]["monto_devolucion_elegible"] == 5_000_000.0

    # Sin origen en activo fijo -> False aunque tenga 2+ períodos
    res_no_af = evaluar_devolucion_art27bis(
        periodos_consecutivos_remanente=3,
        origen_activo_fijo=False,
        remanente_activo_fijo=5_000_000.0,
    )
    _assert_audit_schema(res_no_af)
    assert res_no_af["resultado"]["procede_devolucion"] is False


@pytest.mark.parametrize(
    ("regimen", "anio", "expected_tasa", "expected_idpc", "expected_transitoria"),
    [
        ("14A", 2025, 0.27, 2_700_000.0, False),
        ("14D3", 2025, 0.125, 1_250_000.0, True),
        ("14D3", 2029, 0.25, 2_500_000.0, False),
        ("14D8", 2025, 0.0, 0.0, False),
    ],
)
def test_calcular_idpc_regimenes_y_anios(
    regimen: str,
    anio: int,
    expected_tasa: float,
    expected_idpc: float,
    expected_transitoria: bool,
):
    res = calcular_idpc(
        renta_liquida_imponible=10_000_000.0,
        regimen=regimen,
        anio_comercial=anio,
    )
    _assert_audit_schema(res)
    out = res["resultado"]
    assert out["regimen"] == regimen
    assert out["anio_comercial"] == anio
    assert out["tasa_idpc"] == expected_tasa
    assert out["impuesto_idpc"] == expected_idpc
    assert out["es_tasa_transitoria"] is expected_transitoria


def test_calcular_idpc_perdida_y_regimen_invalido():
    res_perdida = calcular_idpc(renta_liquida_imponible=-500_000.0, regimen="14A", anio_comercial=2025)
    _assert_audit_schema(res_perdida)
    assert res_perdida["resultado"]["base_imponible"] == 0.0
    assert res_perdida["resultado"]["impuesto_idpc"] == 0.0

    with pytest.raises(ValueError):
        calcular_idpc(renta_liquida_imponible=1_000_000.0, regimen="INVALIDO", anio_comercial=2025)


def test_calcular_gastos_rechazados_art21():
    # No atribuible a propietario -> Impuesto Único 40%
    res_no_atr = calcular_gastos_rechazados(monto=1_000_000.0, atribuible_a_socio=False)
    _assert_audit_schema(res_no_atr)
    out_no_atr = res_no_atr["resultado"]
    assert out_no_atr["tipo_tributacion"] == "IMPUESTO_UNICO_40"
    assert out_no_atr["tasa_aplicada"] == 0.40
    assert out_no_atr["impuesto_igc"] == 0.0
    assert out_no_atr["recargo_10"] == 0.0
    assert out_no_atr["impuesto_total"] == 400_000.0

    # Atribuible a socio -> IGC + recargo 10%
    res_atr = calcular_gastos_rechazados(
        monto=1_000_000.0,
        atribuible_a_socio=True,
        tasa_igc_socio=0.23,
    )
    _assert_audit_schema(res_atr)
    out_atr = res_atr["resultado"]
    assert out_atr["tipo_tributacion"] == "IGC_MAS_RECARGO_10"
    assert out_atr["tasa_aplicada"] == 0.33
    assert out_atr["impuesto_igc"] == 230_000.0
    assert out_atr["recargo_10"] == 100_000.0
    assert out_atr["impuesto_total"] == 330_000.0


def test_calcular_ppm_y_comparar_regimenes():
    res_ppm = calcular_ppm(ingresos_brutos=10_000_000.0, tasa_ppm=0.0025)
    _assert_audit_schema(res_ppm)
    assert res_ppm["resultado"]["ppm_a_pagar"] == 25_000.0

    # Bajo tope de 75.000 UF: los 3 regímenes son elegibles
    res_comp = comparar_regimenes(
        ingresos_anuales_uf=25_000.0,
        utilidad_tributaria=10_000_000.0,
        anio_comercial=2025,
    )
    _assert_audit_schema(res_comp)
    regs = res_comp["resultado"]["regimenes"]
    assert regs["14A"]["elegible"] is True
    assert regs["14A"]["idpc_empresa"] == 2_700_000.0
    assert regs["14D3"]["elegible"] is True
    assert regs["14D3"]["idpc_empresa"] == 1_250_000.0
    assert regs["14D8"]["elegible"] is True
    assert regs["14D8"]["idpc_empresa"] == 0.0
    assert res_comp["resultado"]["regimen_menor_idpc_empresa"] == "14D8"

    # Sobre tope de 75.000 UF: solo 14A es elegible
    res_comp_alto = comparar_regimenes(
        ingresos_anuales_uf=80_000.0,
        utilidad_tributaria=10_000_000.0,
        anio_comercial=2025,
    )
    _assert_audit_schema(res_comp_alto)
    regs_alto = res_comp_alto["resultado"]["regimenes"]
    assert regs_alto["14A"]["elegible"] is True
    assert regs_alto["14D3"]["elegible"] is False
    assert regs_alto["14D8"]["elegible"] is False
    assert res_comp_alto["resultado"]["regimen_menor_idpc_empresa"] == "14A"


def test_calcular_prescripcion_3_vs_6_anios():
    # Ordinaria: 3 años
    res_ord = calcular_prescripcion(
        anio_declaracion=2024,
        declaracion_presentada=True,
        maliciosamente_falsa=False,
    )
    _assert_audit_schema(res_ord)
    assert res_ord["resultado"]["tipo_prescripcion"] == "ORDINARIA_3_ANIOS"
    assert res_ord["resultado"]["plazo_anios"] == 3
    assert res_ord["resultado"]["anio_prescripcion_referencial"] == 2027

    # Extraordinaria sin declaración: 6 años
    res_sin_decl = calcular_prescripcion(
        anio_declaracion=2024,
        declaracion_presentada=False,
        maliciosamente_falsa=False,
    )
    _assert_audit_schema(res_sin_decl)
    assert res_sin_decl["resultado"]["tipo_prescripcion"] == "EXTRAORDINARIA_6_ANIOS"
    assert res_sin_decl["resultado"]["plazo_anios"] == 6
    assert res_sin_decl["resultado"]["anio_prescripcion_referencial"] == 2030

    # Extraordinaria declaración maliciosamente falsa: 6 años
    res_malicia = calcular_prescripcion(
        anio_declaracion=2024,
        declaracion_presentada=True,
        maliciosamente_falsa=True,
    )
    _assert_audit_schema(res_malicia)
    assert res_malicia["resultado"]["tipo_prescripcion"] == "EXTRAORDINARIA_6_ANIOS"
    assert res_malicia["resultado"]["plazo_anios"] == 6


def test_calcular_reajuste_interes_ct():
    res = calcular_reajuste_interes_ct(
        monto_impuesto=1_000_000.0,
        meses_atraso=4,
        ipc_acumulado=0.05,
    )
    _assert_audit_schema(res)
    out = res["resultado"]
    assert out["monto_impuesto_nominal"] == 1_000_000.0
    assert out["reajuste_ipc"] == 50_000.0
    assert out["monto_reajustado"] == 1_050_000.0
    assert out["tasa_interes_mensual"] == 0.015
    assert out["tasa_interes_acumulada"] == 0.06
    assert out["interes_penal"] == 63_000.0
    assert out["total_a_pagar"] == 1_113_000.0


# =============================================================================
# 2. Benchmark TaxBench-CL (benchmarks/taxbench-cl/runner.py)
# =============================================================================


def test_taxbench_runner_load_cases_and_run():
    runner_mod = _load_module(
        "taxbench_runner",
        REPO_ROOT / "benchmarks" / "taxbench-cl" / "runner.py",
    )
    runner = runner_mod.TaxBenchRunner(repo_root=REPO_ROOT)

    cases = runner.load_cases()
    assert len(cases) >= 20

    expected_categories = {
        "simple_normativa",
        "empresarial_complejo",
        "vigencia_temporal",
        "calculo_determinista",
        "contradiccion_normativa",
        "abstencion_insuficiente",
    }
    observed_categories = {case.get("categoria") for case in cases}
    assert expected_categories.issubset(observed_categories)

    summary = runner.run()
    assert summary["total"] == len(cases)
    assert summary["exactitud_calculos"] == 1.0
    assert summary["score_global"] >= 0.85


# =============================================================================
# 3. TaxMCPServer (integrations/mcp-server/server.py)
# =============================================================================


def test_tax_mcp_server_calcular_impuesto_y_comparar_regimenes():
    server_mod = _load_module(
        "tax_mcp_server_mod",
        REPO_ROOT / "integrations" / "mcp-server" / "server.py",
    )
    server = server_mod.TaxMCPServer(repo_root=REPO_ROOT)

    # IVA 19%
    iva_args = {"tipo_impuesto": "iva", "monto_clp": 1_000_000, "anio_comercial": 2026}
    resp_iva_1 = server.call_tool("calcular_impuesto", iva_args)
    resp_iva_2 = server.call_tool("calcular_impuesto", iva_args)
    assert resp_iva_1["isError"] is False
    assert resp_iva_1["structuredContent"] == resp_iva_2["structuredContent"]
    assert json.loads(resp_iva_1["content"][0]["text"]) == resp_iva_1["structuredContent"]
    assert resp_iva_1["structuredContent"]["impuesto_determinado_clp"] == 190_000
    assert resp_iva_1["structuredContent"]["tasa_nominal"] == 0.19

    # IDPC General 27%
    resp_14a = server.call_tool(
        "calcular_impuesto",
        {"tipo_impuesto": "idpc_general", "monto_clp": 10_000_000, "anio_comercial": 2026},
    )
    assert resp_14a["isError"] is False
    assert resp_14a["structuredContent"]["impuesto_determinado_clp"] == 2_700_000
    assert resp_14a["structuredContent"]["tasa_nominal"] == 0.27

    # IDPC Pro Pyme 12.5% (2026)
    resp_14d3 = server.call_tool(
        "calcular_impuesto",
        {"tipo_impuesto": "idpc_propyme", "monto_clp": 10_000_000, "anio_comercial": 2026},
    )
    assert resp_14d3["isError"] is False
    assert resp_14d3["structuredContent"]["impuesto_determinado_clp"] == 1_250_000
    assert resp_14d3["structuredContent"]["tasa_nominal"] == 0.125

    # Comparar regímenes (14A, 14D3, 14D8)
    comp_args = {
        "utilidad_clp": 20_000_000,
        "ingresos_anuales_uf": 15_000,
        "retiros_clp": 10_000_000,
        "anio_comercial": 2026,
    }
    resp_comp_1 = server.call_tool("comparar_regimenes", comp_args)
    resp_comp_2 = server.call_tool("comparar_regimenes", comp_args)
    assert resp_comp_1["isError"] is False
    assert resp_comp_1["structuredContent"] == resp_comp_2["structuredContent"]

    comp_data = resp_comp_1["structuredContent"]
    assert len(comp_data["comparacion"]) == 3
    assert comp_data["comparacion"][0]["tasa_idpc"] == 0.27
    assert comp_data["comparacion"][0]["idpc_empresa_clp"] == 5_400_000
    assert comp_data["comparacion"][1]["tasa_idpc"] == 0.125
    assert comp_data["comparacion"][1]["idpc_empresa_clp"] == 2_500_000
    assert comp_data["comparacion"][2]["tasa_idpc"] == 0.0
    assert comp_data["comparacion"][2]["idpc_empresa_clp"] == 0
