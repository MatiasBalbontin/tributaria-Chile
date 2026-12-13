"""Benchmark de latencia p50/p95 para TemporalEngine y las 11 herramientas MCP."""

from __future__ import annotations

import importlib.util
import json
import logging
import statistics
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from config.settings import OperationalSettings, Settings  # noqa: E402
from temporal.engine import TemporalEngine  # noqa: E402

_SERVER_PATH = REPO_ROOT / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_bench_mod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def _measure(fn: Any, iterations: int = 100) -> tuple[dict[str, float], Any]:
    latencies_ms: list[float] = []
    last_res: Any = None
    for _ in range(iterations):
        t0 = time.perf_counter()
        last_res = fn()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    latencies_ms.sort()
    return (
        {
            "p50_ms": round(statistics.median(latencies_ms), 4),
            "p95_ms": round(_percentile(latencies_ms, 95), 4),
            "mean_ms": round(statistics.mean(latencies_ms), 4),
        },
        last_res,
    )


def run_benchmark(iterations: int = 80) -> dict[str, Any]:
    base_settings = Settings.from_repo_root(REPO_ROOT)
    bench_settings = Settings(
        paths=base_settings.paths,
        operational=OperationalSettings(
            rate_limit_max_requests=100_000,
            rate_limit_window_seconds=60.0,
            log_level="CRITICAL",
        ),
    )

    # Silencia logger durante benchmark para medición limpia
    logging.getLogger("tributaria_chile.mcp").setLevel(logging.CRITICAL)

    # 1. TemporalEngine directo
    eng_base = TemporalEngine(settings=bench_settings, use_cache=False)
    eng_opt = TemporalEngine(settings=bench_settings, use_cache=True)
    # Warmup 1 call para caché optimizada
    eng_opt.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-12-13")
    eng_opt.obtener_tasa_idpc("14D3", 2026)

    vig_base_stats, vig_base_res = _measure(
        lambda: eng_base.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-12-13"),
        iterations=iterations,
    )
    vig_opt_stats, vig_opt_res = _measure(
        lambda: eng_opt.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-12-13"),
        iterations=iterations,
    )
    assert vig_base_res == vig_opt_res

    tasa_base_stats, tasa_base_res = _measure(
        lambda: eng_base.obtener_tasa_idpc("14D3", 2026),
        iterations=iterations,
    )
    tasa_opt_stats, tasa_opt_res = _measure(
        lambda: eng_opt.obtener_tasa_idpc("14D3", 2026),
        iterations=iterations,
    )
    assert tasa_base_res == tasa_opt_res

    # 2. Las 11 herramientas MCP
    srv_base = TaxMCPServer(settings=bench_settings, temporal_engine=eng_base)
    srv_base._use_cache = False
    srv_opt = TaxMCPServer(settings=bench_settings, temporal_engine=eng_opt)
    srv_opt._use_cache = True

    tool_cases: list[tuple[str, dict[str, Any]]] = [
        ("buscar_normativa", {"query": "credito fiscal activo fijo", "top_k": 3}),
        ("obtener_articulo", {"norma_id": "dl-825-ley-impuesto-ventas-servicios", "articulo": "27 bis"}),
        ("consultar_vigencia", {"norma_id": "dl-824-ley-impuesto-renta", "fecha": "2026-12-13"}),
        ("buscar_oficios_sii", {"query": "pro pyme", "anio": 2025}),
        ("buscar_jurisprudencia", {"query": "iva credito", "materia": "iva"}),
        ("calcular_impuesto", {"tipo_impuesto": "idpc_propyme", "monto_clp": 10000000, "anio_comercial": 2026}),
        ("comparar_regimenes", {"utilidad_clp": 50000000, "ingresos_anuales_uf": 20000, "anio_comercial": 2026}),
        ("analizar_cumplimiento", {"escenario": "empresa factura IVA mensual F29", "fecha_aplicacion": "2026-12-13"}),
        ("verificar_cita", {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14", "fecha_aplicacion": "2026-12-13"}),
        ("obtener_calendario", {"anio": 2026, "mes": 4}),
        ("detectar_cambios", {"desde": "2026-01-01"}),
    ]

    mcp_results: dict[str, Any] = {}
    for tool_name, args in tool_cases:
        # Warmup opt
        srv_opt.call_tool(tool_name, args)
        b_stats, b_res = _measure(lambda t=tool_name, a=args: srv_base.call_tool(t, a), iterations=30)
        o_stats, o_res = _measure(lambda t=tool_name, a=args: srv_opt.call_tool(t, a), iterations=30)
        assert b_res["structuredContent"] == o_res["structuredContent"], f"Semántica distinta en {tool_name}"
        speedup_p50 = round(b_stats["p50_ms"] / o_stats["p50_ms"], 2) if o_stats["p50_ms"] > 0 else 0.0
        mcp_results[tool_name] = {
            "baseline": b_stats,
            "optimized": o_stats,
            "speedup_p50_x": speedup_p50,
        }

    report = {
        "iterations_temporal": iterations,
        "iterations_mcp": 30,
        "temporal_engine": {
            "consultar_vigencia": {
                "baseline": vig_base_stats,
                "optimized": vig_opt_stats,
                "speedup_p50_x": round(vig_base_stats["p50_ms"] / vig_opt_stats["p50_ms"], 2)
                if vig_opt_stats["p50_ms"] > 0
                else 0.0,
            },
            "obtener_tasa_idpc": {
                "baseline": tasa_base_stats,
                "optimized": tasa_opt_stats,
                "speedup_p50_x": round(tasa_base_stats["p50_ms"] / tasa_opt_stats["p50_ms"], 2)
                if tasa_opt_stats["p50_ms"] > 0
                else 0.0,
            },
        },
        "mcp_tools": mcp_results,
    }

    out_path = Path(__file__).resolve().parent / "results.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    summary = run_benchmark()
    print(json.dumps(summary["temporal_engine"], ensure_ascii=False, indent=2))
