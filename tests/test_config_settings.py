"""Pruebas unitarias para config/settings.py e inyección de configuración."""

from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

from config.settings import OperationalSettings, get_settings
from temporal.engine import TemporalEngine

_SERVER_PATH = Path(__file__).resolve().parent.parent / "integrations" / "mcp-server" / "server.py"
_SPEC = importlib.util.spec_from_file_location("mcp_server_module", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SERVER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SERVER_MOD)
TaxMCPServer = _SERVER_MOD.TaxMCPServer


def test_settings_runs_from_custom_directory(tmp_path: Path) -> None:
    """El proyecto puede inicializarse desde un directorio de instalación distinto."""
    (tmp_path / "temporal" / "vigencias").mkdir(parents=True)
    (tmp_path / "data" / "tasas").mkdir(parents=True)
    (tmp_path / "index").mkdir(parents=True)
    (tmp_path / "monitoring").mkdir(parents=True)

    (tmp_path / "temporal" / "vigencias" / "registro-vigencias.json").write_text(
        json.dumps({"normas": {}}), encoding="utf-8"
    )
    (tmp_path / "data" / "tasas" / "tasas-idpc-pro-pyme.json").write_text(
        json.dumps(
            {
                "regimenes": {
                    "14D3": {
                        "nombre": "Pro Pyme General",
                        "impuesto": "IDPC",
                        "periodos": [
                            {
                                "anio_comercial_desde": 2020,
                                "anio_comercial_hasta": None,
                                "tasa": 0.25,
                                "es_transitoria": False,
                                "base_legal": "Art. 14 D N° 3 LIR",
                                "condiciones_transitorias": None,
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "index" / "hashes.json").write_text("{}", encoding="utf-8")

    settings = get_settings(repo_root=tmp_path)
    assert settings.paths.repo_root == tmp_path.resolve()
    assert settings.today_iso() == date.today().isoformat()
    assert settings.current_year == date.today().year

    engine = TemporalEngine(settings=settings)
    tasa = engine.obtener_tasa_idpc("14D3", 2026)
    assert tasa["tasa"] == 0.25

    server = TaxMCPServer(settings=settings, temporal_engine=engine)
    assert server.repo_root == tmp_path.resolve()


def test_operational_settings_validation() -> None:
    """OperationalSettings rechaza valores inválidos."""
    with pytest.raises(ValueError):
        OperationalSettings(default_valor_utm=-100)
    with pytest.raises(ValueError):
        OperationalSettings(log_level="INVALID_LEVEL")
    with pytest.raises(ValueError):
        OperationalSettings(rate_limit_max_requests=0)
