"""
tests/test_audit_regressions.py
Suite de pruebas unitarias y de regresión derivadas de la auditoría legal y técnica:
1. Regresiones de auditoría legal en normativa/ y scripts/config.yaml.
2. Regresiones de determinismo, índices y validación estricta de anclas en scripts/build_indices.py.
3. Pruebas unitarias aisladas (sin red) para scripts/monitor-normativa.py.
"""

import importlib.util
import json
import re
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMATIVA_DIR = REPO_ROOT / "normativa"
INDEX_DIR = REPO_ROOT / "index"
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _load_module(module_name: str, file_path: Path):
    """Carga un módulo Python desde una ruta arbitraria (soporta guiones en el nombre)."""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    assert spec is not None and spec.loader is not None, f"No se pudo cargar {file_path}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _extract_markdown_section(content: str, heading_marker: str) -> str:
    """Extrae una sección de vigente.md desde su encabezado hasta el siguiente encabezado '### ' o '## '."""
    start = content.find(heading_marker)
    assert start != -1, f"No se encontró la sección '{heading_marker}'"
    rest = content[start + len(heading_marker) :]
    match = re.search(r"\n#{2,3}\s+", rest)
    if match:
        return content[start : start + len(heading_marker) + match.start()]
    return content[start:]


# =============================================================================
# 1. Regresiones de Auditoría Legal
# =============================================================================


def test_dl825_art27_remanente_uses_utm_not_uf():
    """Verifica que DL 825 reajuste el remanente de crédito fiscal por UTM y no por UF."""
    vigente_path = NORMATIVA_DIR / "iva" / "leyes" / "dl-825-ley-impuesto-ventas-servicios" / "vigente.md"
    content = vigente_path.read_text(encoding="utf-8")

    assert re.search(r"remanente.*reajusta.*UTM", content, re.IGNORECASE), (
        "DL 825 debe indicar reajuste del remanente de crédito fiscal en UTM"
    )
    assert not re.search(r"remanente.*reajusta.*\bUF\b", content, re.IGNORECASE), (
        "DL 825 no debe referenciar UF para el reajuste del remanente de crédito fiscal"
    )


def test_dl825_art27_bis_uses_two_periods_not_six():
    """Verifica que Art. 27 bis de DL 825 exija '2 o más períodos' y no '6 o más períodos'."""
    vigente_path = NORMATIVA_DIR / "iva" / "leyes" / "dl-825-ley-impuesto-ventas-servicios" / "vigente.md"
    content = vigente_path.read_text(encoding="utf-8")
    art27_bis = _extract_markdown_section(content, 'id="articulo-27bis"')

    assert "2 o más períodos" in art27_bis, "Art. 27 bis debe especificar '2 o más períodos'"
    assert "6 o más períodos" not in content, "DL 825 no debe contener el umbral obsoleto '6 o más períodos'"


def test_ley18046_idnorma_references_and_no_500_shareholders_threshold():
    """Verifica idNorma=29473 (Ley 18.046), idNorma=29472 (Ley 18.045) y ausencia de '500 o más accionistas'."""
    ley_dir = NORMATIVA_DIR / "cumplimiento" / "leyes" / "ley-18046-sociedades-anonimas"
    vigente_content = (ley_dir / "vigente.md").read_text(encoding="utf-8")
    meta_data = json.loads((ley_dir / "meta.json").read_text(encoding="utf-8"))
    config_data = yaml.safe_load((SCRIPTS_DIR / "config.yaml").read_text(encoding="utf-8"))

    # Ley 18.046 -> idNorma=29473 (y no 29460)
    assert "idNorma=29473" in vigente_content
    assert "idNorma=29460" not in vigente_content

    assert "idNorma=29473" in meta_data.get("fuente_oficial_url", "")
    assert "idNorma=29473" in meta_data.get("url_canonica_bcn", "")
    assert "idNorma=29460" not in json.dumps(meta_data)

    bcn_endpoints = config_data["sources"]["BCN_Leyes"]["endpoints"]
    assert "idNorma=29473" in bcn_endpoints["ley_18046"]
    assert "idNorma=29460" not in bcn_endpoints["ley_18046"]

    # Ley 18.045 -> idNorma=29472 (y no 29459) en vigente.md
    assert "idNorma=29472" in vigente_content
    assert "idNorma=29459" not in vigente_content

    # Umbral derogado de 500 accionistas eliminado
    assert "500 o más accionistas" not in vigente_content


def test_dl824_art14d3_pro_pyme_general_rates():
    """Verifica que Art. 14 D N° 3 Pro Pyme General incluya tasas 12,5% (2025-2027) y 25% permanente."""
    vigente_path = NORMATIVA_DIR / "impuesto-renta" / "leyes" / "dl-824-ley-impuesto-renta" / "vigente.md"
    content = vigente_path.read_text(encoding="utf-8")
    art14 = _extract_markdown_section(content, 'id="articulo-14"')

    assert "Pro Pyme General" in art14
    assert "Art. 14 letra D N° 3" in art14
    assert "12,5%" in art14
    assert "2025" in art14 and "2027" in art14
    assert "25%" in art14


# =============================================================================
# 2. Regresiones de build_indices.py
# =============================================================================


def test_build_indices_determinism(tmp_path, monkeypatch):
    """Verifica que generar_metadata_completo y main() produzcan salidas determinísticas."""
    build_indices = _load_module("build_indices", SCRIPTS_DIR / "build_indices.py")
    monkeypatch.setattr(build_indices, "INDEX_DIR", tmp_path)

    documentos = build_indices.recolectar_documentos()
    meta_1 = build_indices.generar_metadata_completo(documentos)
    meta_2 = build_indices.generar_metadata_completo(documentos)

    assert meta_1["fecha_generacion"] == meta_2["fecha_generacion"]
    assert meta_1 == meta_2

    build_indices.main()
    first_run = (tmp_path / "metadata-completo.json").read_text(encoding="utf-8")

    build_indices.main()
    second_run = (tmp_path / "metadata-completo.json").read_text(encoding="utf-8")

    assert first_run == second_run


def test_relaciones_tematicas_index_exists_and_valid_json():
    """Verifica que index/relaciones-tematicas.json exista y sea un JSON válido no vacío."""
    rel_path = INDEX_DIR / "relaciones-tematicas.json"
    assert rel_path.exists(), f"Falta el índice {rel_path}"
    data = json.loads(rel_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert len(data) > 0


def test_generar_cross_references_raises_on_missing_anchor():
    """Verifica que generar_cross_references lance ValueError si falta un ancla en vigente.md."""
    build_indices = _load_module("build_indices", SCRIPTS_DIR / "build_indices.py")

    synthetic_docs = [
        {
            "meta": {
                "id": "norma-prueba",
                "nombre": "Norma de Prueba",
                "fuente_oficial_url": "https://www.bcn.cl/leychile/navegar?idNorma=1",
                "hash_sha256": "a" * 64,
                "fecha_consulta": "2026-11-28",
                "tributos": ["iva"],
                "articulos_clave": [
                    {
                        "numero": "999",
                        "titulo": "Artículo Sin Ancla",
                        "relevancia": "alta",
                        "descripcion": "Caso de regresión para ancla faltante",
                    }
                ],
            },
            "dir_path": "normativa/iva/leyes/norma-prueba",
            "vigente_path": "normativa/iva/leyes/norma-prueba/vigente.md",
            "contenido": "# Norma de Prueba\n\nContenido sin ancla para el artículo 999.\n",
            "meta_path": "normativa/iva/leyes/norma-prueba/meta.json",
        }
    ]

    with pytest.raises(ValueError):
        build_indices.generar_cross_references(synthetic_docs)


# =============================================================================
# 3. Pruebas unitarias de monitor-normativa.py (sin red)
# =============================================================================


def _make_fake_response(body: bytes, status: int = 200):
    """Construye un context manager simulado compatible con urllib.request.urlopen."""
    resp = MagicMock()
    resp.read.return_value = body
    resp.status = status
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


def _build_isolated_monitor(tmp_path, monkeypatch, config_override=None):
    """Instancia NormativaMonitor aislado en tmp_path sin tocar archivos del repo."""
    monitor_mod = _load_module("monitor_normativa", SCRIPTS_DIR / "monitor-normativa.py")
    monkeypatch.setattr(monitor_mod, "REPO_ROOT", tmp_path)
    (tmp_path / "index").mkdir(parents=True, exist_ok=True)
    (tmp_path / "monitoring").mkdir(parents=True, exist_ok=True)

    monitor = monitor_mod.NormativaMonitor()
    if config_override is not None:
        monitor.config = config_override
    return monitor_mod, monitor


def test_monitor_html_normalization_ignores_script_style_whitespace_and_detects_text_change(tmp_path, monkeypatch):
    """Verifica que la normalización HTML ignore script/style/espacios y detecte cambios reales de texto."""
    config = {
        "sources": {
            "BCN_Leyes": {
                "enabled": True,
                "endpoints": {"dl_824": "https://www.bcn.cl/leychile/navegar?idNorma=6368"},
            }
        },
        "paths": {"sources_dir": "_sources", "hashes_file": "index/hashes.json"},
        "advanced": {"timeout_segundos": 5, "reintentos": 0},
    }
    _, monitor = _build_isolated_monitor(tmp_path, monkeypatch, config_override=config)

    html_v1 = (
        b"<html><head>"
        b"<style>body { color: red; }</style>"
        b"<script>var ts = 100;</script>"
        b"</head><body><p>Impuesto de Primera Categoria 25%</p></body></html>"
    )
    html_v1_noisy = (
        b"<html><head>"
        b"<style>body { color: blue; font-size: 14px; }</style>"
        b"<script>var ts = 99999; console.log('noise');</script>"
        b"</head><body>\n   <p>Impuesto de Primera   Categoria 25%</p>\n</body></html>"
    )
    html_v2_changed = (
        b"<html><head><style>body { color: blue; }</style></head>"
        b"<body><p>Impuesto de Primera Categoria 27%</p></body></html>"
    )

    with patch.object(urllib.request, "urlopen", return_value=_make_fake_response(html_v1)):
        monitor._revisar_fuentes()
    assert monitor.cambios_detectados == []

    with patch.object(urllib.request, "urlopen", return_value=_make_fake_response(html_v1_noisy)):
        monitor._revisar_fuentes()
    assert monitor.cambios_detectados == [], "Cambios en script/style/whitespace no deben disparar alerta"

    with patch.object(urllib.request, "urlopen", return_value=_make_fake_response(html_v2_changed)):
        monitor._revisar_fuentes()
    assert len(monitor.cambios_detectados) == 1
    assert monitor.cambios_detectados[0]["id"] == "dl_824"


def test_monitor_revisar_fuentes_processes_bcn_and_sii_when_enabled(tmp_path, monkeypatch):
    """Verifica que _revisar_fuentes consulte tanto BCN_Leyes como SII_Normativa cuando están habilitados."""
    config = {
        "sources": {
            "BCN_Leyes": {
                "enabled": True,
                "endpoints": {"dl_824": "https://www.bcn.cl/leychile/navegar?idNorma=6368"},
            },
            "SII_Normativa": {
                "enabled": True,
                "endpoints": {"circulares": "https://www.sii.cl/normativa_legislacion/circulares/"},
            },
        },
        "paths": {"sources_dir": "_sources", "hashes_file": "index/hashes.json"},
        "advanced": {"timeout_segundos": 5, "reintentos": 0},
    }
    _, monitor = _build_isolated_monitor(tmp_path, monkeypatch, config_override=config)

    called_urls = []

    def fake_urlopen(req, timeout=5):
        called_urls.append(req.full_url)
        return _make_fake_response(b"<html><body>Contenido normativo</body></html>")

    with patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
        monitor._revisar_fuentes()

    assert "https://www.bcn.cl/leychile/navegar?idNorma=6368" in called_urls
    assert "https://www.sii.cl/normativa_legislacion/circulares/" in called_urls
    assert "dl_824" in monitor.hashes_data
    assert "circulares" in monitor.hashes_data


def test_monitor_enviar_notificacion_smtp_and_graceful_unset(tmp_path, monkeypatch, capsys):
    """Verifica envío SMTP con variables configuradas y registro elegante cuando no lo están."""
    _, monitor = _build_isolated_monitor(tmp_path, monkeypatch)
    monitor.cambios_detectados = [
        {
            "id": "dl_824",
            "url": "https://www.bcn.cl/leychile/navegar?idNorma=6368",
            "hash_previo": "a" * 64,
            "hash_nuevo": "b" * 64,
            "fecha": "2026-12-13T00:00:00",
            "snapshot": "_sources/dl_824.html",
        }
    ]
    monkeypatch.delenv("MONITOR_WEBHOOK_URL", raising=False)

    # Caso 1: Variables SMTP configuradas -> invoca smtplib.SMTP
    monkeypatch.setenv("MONITOR_EMAIL_TO", "auditoria@ejemplo.cl")
    monkeypatch.setenv("SMTP_HOST", "smtp.ejemplo.cl")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "bot@ejemplo.cl")
    monkeypatch.setenv("SMTP_PASS", "secret-token")

    with patch("smtplib.SMTP") as mock_smtp:
        monitor._enviar_notificacion()
        mock_smtp.assert_called_once()
        assert mock_smtp.call_args[0][0] == "smtp.ejemplo.cl"

    # Caso 2: Variables no configuradas -> no invoca SMTP y registra mensaje en log
    monkeypatch.delenv("MONITOR_EMAIL_TO", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASS", raising=False)
    capsys.readouterr()

    with patch("smtplib.SMTP") as mock_smtp:
        monitor._enviar_notificacion()
        mock_smtp.assert_not_called()

    captured = capsys.readouterr()
    assert "MONITOR_EMAIL_TO" in captured.out
