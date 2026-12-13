"""Pruebas de rendimiento, invalidación de caché por hashes.json, singleton y thread-safety."""

from __future__ import annotations

import importlib.util
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from config.settings import OperationalSettings, Settings
from temporal.engine import TemporalEngine

_SERVER_PATH = Path(__file__).resolve().parent.parent / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_perf_mod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer


def test_temporal_cache_invalidates_when_hashes_or_source_changes(tmp_path: Path) -> None:
    """La caché de TemporalEngine se invalida automáticamente si cambia index/hashes.json."""
    (tmp_path / "temporal" / "vigencias").mkdir(parents=True)
    (tmp_path / "data" / "tasas").mkdir(parents=True)
    (tmp_path / "index").mkdir(parents=True)

    vigencias_file = tmp_path / "temporal" / "vigencias" / "registro-vigencias.json"
    tasas_file = tmp_path / "data" / "tasas" / "tasas-idpc-pro-pyme.json"
    hashes_file = tmp_path / "index" / "hashes.json"

    vigencias_file.write_text(json.dumps({"normas": {}}), encoding="utf-8")
    tasas_file.write_text(
        json.dumps(
            {
                "regimenes": {
                    "14D3": {
                        "nombre": "Pro Pyme",
                        "impuesto": "IDPC",
                        "periodos": [
                            {
                                "anio_comercial_desde": 2025,
                                "anio_comercial_hasta": 2027,
                                "tasa": 0.125,
                                "es_transitoria": True,
                                "base_legal": "Ley 21.713",
                                "condiciones_transitorias": None,
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    hashes_file.write_text(json.dumps({"corpus": "v1"}), encoding="utf-8")

    settings = Settings.from_repo_root(tmp_path)
    engine = TemporalEngine(settings=settings, use_cache=True)

    r1 = engine.obtener_tasa_idpc("14D3", 2026)
    assert r1["tasa"] == 0.125

    # Modificar tasa en disco y actualizar index/hashes.json
    tasas_file.write_text(
        json.dumps(
            {
                "regimenes": {
                    "14D3": {
                        "nombre": "Pro Pyme",
                        "impuesto": "IDPC",
                        "periodos": [
                            {
                                "anio_comercial_desde": 2025,
                                "anio_comercial_hasta": 2027,
                                "tasa": 0.15,
                                "es_transitoria": True,
                                "base_legal": "Ley test",
                                "condiciones_transitorias": None,
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    hashes_file.write_text(json.dumps({"corpus": "v2"}), encoding="utf-8")
    time.sleep(0.06)

    r2 = engine.obtener_tasa_idpc("14D3", 2026)
    assert r2["tasa"] == 0.15


def test_mcp_graph_singleton_and_thread_safety() -> None:
    """TaxKnowledgeGraph se comparte como singleton y las llamadas concurrentes son seguras."""
    base = Settings.from_repo_root()
    settings = Settings(
        paths=base.paths,
        operational=OperationalSettings(rate_limit_max_requests=5000, log_level="ERROR"),
    )
    s1 = TaxMCPServer(settings=settings)
    s2 = TaxMCPServer(settings=settings)
    assert s1.graph is s2.graph

    def _worker(idx: int) -> bool:
        res = s1.call_tool(
            "consultar_vigencia",
            {"norma_id": "dl-824-ley-impuesto-renta", "fecha": "2026-12-13"},
            session_id=f"worker-{idx % 4}",
        )
        return not res["isError"] and res["structuredContent"]["vigente"] is True

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_worker, range(40)))
    assert all(outcomes)
