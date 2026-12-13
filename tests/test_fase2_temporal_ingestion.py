"""
tests/test_fase2_temporal_ingestion.py
Pruebas de Fase 2:
1. Existencia de texto-oficial.md y analisis.md para las 4 leyes principales.
2. Validación de archivos JSON de datos (tasas, indicadores, vencimientos 2026).
3. Motor temporal TemporalEngine (consultar_vigencia y obtener_tasa_idpc).
4. Pruebas unitarias aisladas (sin red) para bcn_connector, sii_connector y build_indices.
"""

import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from pipelines.ingestion.bcn_connector import fetch_norma, parse_bcn_html
from pipelines.ingestion.sii_connector import fetch_sii_catalog, parse_sii_catalog_html

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMATIVA_DIR = REPO_ROOT / "normativa"
DATA_DIR = REPO_ROOT / "data"
SCRIPTS_DIR = REPO_ROOT / "scripts"

MAIN_LAW_DIRS = [
    NORMATIVA_DIR / "impuesto-renta" / "leyes" / "dl-824-ley-impuesto-renta",
    NORMATIVA_DIR / "iva" / "leyes" / "dl-825-ley-impuesto-ventas-servicios",
    NORMATIVA_DIR / "cumplimiento" / "leyes" / "dl-830-codigo-tributario",
    NORMATIVA_DIR / "cumplimiento" / "leyes" / "ley-18046-sociedades-anonimas",
]


def _import_temporal_engine():
    """Localiza e importa TemporalEngine desde los módulos esperados del proyecto."""
    candidates = [
        "temporal.engine",
        "temporal",
        "pipelines.temporal.engine",
        "pipelines.temporal",
        "pipelines.temporal_engine",
        "scripts.temporal_engine",
        "utils.temporal_engine",
        "core.temporal",
        "temporal_engine",
    ]
    for mod_name in candidates:
        try:
            module = importlib.import_module(mod_name)
        except ImportError:
            continue
        if hasattr(module, "TemporalEngine"):
            return module.TemporalEngine
    raise ImportError(
        "No se encontró TemporalEngine en ninguno de los módulos esperados: "
        + ", ".join(candidates)
    )


def _make_fake_response(body: bytes, status: int = 200):
    """Construye un context manager simulado compatible con urllib.request.urlopen."""
    resp = MagicMock()
    resp.read.return_value = body
    resp.status = status
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


# =============================================================================
# 1. Corpus normativo: texto-oficial.md y analisis.md en las 4 leyes principales
# =============================================================================


@pytest.mark.parametrize("law_dir", MAIN_LAW_DIRS, ids=lambda p: p.name)
def test_main_laws_have_texto_oficial_and_analisis(law_dir: Path):
    """Verifica que las 4 leyes principales cuenten con texto-oficial.md y analisis.md."""
    texto_oficial = law_dir / "texto-oficial.md"
    analisis = law_dir / "analisis.md"

    assert texto_oficial.exists(), f"Falta texto-oficial.md en {law_dir}"
    assert texto_oficial.read_text(encoding="utf-8").strip(), (
        f"texto-oficial.md está vacío en {law_dir}"
    )

    assert analisis.exists(), f"Falta analisis.md en {law_dir}"
    assert analisis.read_text(encoding="utf-8").strip(), (
        f"analisis.md está vacío en {law_dir}"
    )


# =============================================================================
# 2. Datos JSON de Fase 2
# =============================================================================


@pytest.mark.parametrize(
    "rel_path",
    [
        "tasas/tasas-idpc-pro-pyme.json",
        "utm-uta-uf/indicadores.json",
        "calendario-tributario/vencimientos-2026.json",
    ],
)
def test_fase2_data_json_files_are_valid(rel_path: str):
    """Verifica que los archivos JSON de tasas, indicadores y vencimientos 2026 sean válidos."""
    json_path = DATA_DIR / rel_path
    assert json_path.exists(), f"Archivo de datos faltante: {json_path}"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert isinstance(data, (dict, list))
    assert len(data) > 0


# =============================================================================
# 3. TemporalEngine: vigencias históricas/actuales y tasas IDPC
# =============================================================================


def test_temporal_engine_consultar_vigencia_distinguishes_dates():
    """Verifica que TemporalEngine.consultar_vigencia distinga fechas 2022, 2025 y 2026."""
    TemporalEngine = _import_temporal_engine()
    engine = TemporalEngine()

    res_2022 = engine.consultar_vigencia("dl-824-ley-impuesto-renta", "2022-06-01")
    res_2025 = engine.consultar_vigencia("dl-824-ley-impuesto-renta", "2025-06-01")
    res_2026 = engine.consultar_vigencia("dl-824-ley-impuesto-renta", "2026-06-01")

    assert res_2022 is not None
    assert res_2025 is not None
    assert res_2026 is not None
    assert res_2022 != res_2025


def test_temporal_engine_obtener_tasa_idpc():
    """Verifica tasas IDPC para 14D3 (2025, 2028, 2029) y 14A."""
    TemporalEngine = _import_temporal_engine()
    engine = TemporalEngine()

    assert engine.obtener_tasa_idpc("14D3", 2025)["tasa"] == pytest.approx(0.125)
    assert engine.obtener_tasa_idpc("14D3", 2028)["tasa"] == pytest.approx(0.15)
    assert engine.obtener_tasa_idpc("14D3", 2029)["tasa"] == pytest.approx(0.25)
    assert engine.obtener_tasa_idpc("14A", 2025)["tasa"] == pytest.approx(0.27)


# =============================================================================
# 4. Conectores de ingesta (sin red)
# =============================================================================


def test_parse_bcn_html_extracts_title_text_hash_and_articles():
    """Verifica extracción de título, texto normalizado, SHA-256 y artículos desde BCN HTML."""
    sample_html = """
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <title>BCN Ley Chile - DL 824</title>
        <style>body { font-family: sans-serif; }</style>
        <script>console.log("ignorar este script");</script>
    </head>
    <body>
        <h1>Decreto Ley N° 824 - Ley sobre Impuesto a la Renta</h1>
        <p>Artículo 1°.- Establécese un impuesto a la renta.</p>
        <p>Artículo 14.- Régimen de tributación de las rentas.</p>
        <p>Art. 27 bis.- Remanente de crédito fiscal.</p>
        <p>Véase además el Artículo 14 anterior.</p>
    </body>
    </html>
    """
    result = parse_bcn_html(sample_html, id_norma="6368")

    assert result["id_norma"] == "6368"
    assert result["url"] == "https://www.bcn.cl/leychile/navegar?idNorma=6368"
    assert result["title"] == "Decreto Ley N° 824 - Ley sobre Impuesto a la Renta"
    assert "ignorar este script" not in result["text"]
    assert "font-family" not in result["text"]
    assert result["sha256"] == hashlib.sha256(result["text"].encode("utf-8")).hexdigest()
    assert len(result["sha256"]) == 64
    assert result["articles"] == ["1", "14", "27 bis"]


def test_fetch_norma_uses_urlopen_mocked():
    """Verifica fetch_norma con urllib.request.urlopen mockeado (sin red)."""
    body = b"<html><body><h1>Ley 18.046</h1><p>Art\xc3\xadculo 41.- Deberes.</p></body></html>"
    fake_resp = _make_fake_response(body)

    with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
        result = fetch_norma("29473", timeout=10)

    mock_open.assert_called_once()
    assert result["id_norma"] == "29473"
    assert result["title"] == "Ley 18.046"
    assert result["articles"] == ["41"]


def test_parse_sii_catalog_html_circulares_resoluciones_oficios():
    """Verifica parse_sii_catalog_html para Circulares, Resoluciones y Oficios del SII."""
    circular_html = """
    <html><body>
      <table>
        <tr>
          <td><a href="/normativa_legislacion/circulares/2025/circu12.pdf">Circular N° 12</a></td>
          <td>del 15 de marzo de 2025 - Imparte instrucciones sobre Ley 21.713.</td>
        </tr>
        <tr>
          <td><a href="https://www.sii.cl/normativa_legislacion/circulares/2024/circu48.pdf">
            Circular N° 48 de 2024</a></td>
          <td>Modificaciones al Art. 14 D N° 3.</td>
        </tr>
      </table>
    </body></html>
    """
    circulares = parse_sii_catalog_html(circular_html, tipo="circular")
    assert len(circulares) == 2
    assert circulares[0]["tipo"] == "circular"
    assert circulares[0]["numero"] == "12"
    assert circulares[0]["year"] == 2025
    assert circulares[0]["url"] == (
        "https://www.sii.cl/normativa_legislacion/circulares/2025/circu12.pdf"
    )
    assert "Ley 21.713" in circulares[0]["summary"]

    resolucion_html = """
    <ul>
      <li>
        <a href="/normativa_legislacion/resoluciones/2026/reso45.pdf">
          Resolución Ex. SII N° 45 del 20 de enero de 2026
        </a>
      </li>
    </ul>
    """
    resoluciones = parse_sii_catalog_html(resolucion_html, tipo="resolucion")
    assert len(resoluciones) == 1
    assert resoluciones[0]["tipo"] == "resolucion"
    assert resoluciones[0]["numero"] == "45"
    assert resoluciones[0]["year"] == 2026

    oficio_html = """
    <p>
      <a href="/normativa_legislacion/oficios/2025/ofic2345.htm">
        Oficio Ordinario N° 2345 de 2025 - Tributación servicios digitales
      </a>
    </p>
    """
    oficios = parse_sii_catalog_html(oficio_html, tipo="oficio")
    assert len(oficios) == 1
    assert oficios[0]["tipo"] == "oficio"
    assert oficios[0]["numero"] == "2345"
    assert oficios[0]["year"] == 2025


def test_fetch_sii_catalog_uses_urlopen_mocked():
    """Verifica fetch_sii_catalog con urllib.request.urlopen mockeado (sin red)."""
    body = (
        b"<html><body><ul>"
        b"<li><a href='circu7.pdf'>Circular N\xc2\xb0 7 de 2025</a></li>"
        b"</ul></body></html>"
    )
    fake_resp = _make_fake_response(body)
    catalog_url = "https://www.sii.cl/normativa_legislacion/circulares/2025/indcir2025.htm"

    with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
        entries = fetch_sii_catalog(catalog_url, tipo="circular", timeout=10)

    mock_open.assert_called_once()
    assert len(entries) == 1
    assert entries[0]["numero"] == "7"
    assert entries[0]["year"] == 2025
    assert entries[0]["url"] == (
        "https://www.sii.cl/normativa_legislacion/circulares/2025/circu7.pdf"
    )


# =============================================================================
# 5. Indexer enhancement: texto_oficial_md y analisis_md en build_indices.py
# =============================================================================


def test_build_indices_detects_optional_texto_oficial_and_analisis(tmp_path, monkeypatch):
    """Verifica que recolectar_documentos y generar_metadata_completo incluyan campos opcionales."""
    spec = importlib.util.spec_from_file_location("build_indices", SCRIPTS_DIR / "build_indices.py")
    assert spec is not None and spec.loader is not None
    build_indices = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_indices)

    norma_con = tmp_path / "normativa" / "iva" / "norma-con-extras"
    norma_sin = tmp_path / "normativa" / "iva" / "norma-sin-extras"
    norma_con.mkdir(parents=True)
    norma_sin.mkdir(parents=True)

    (norma_con / "vigente.md").write_text('<a id="articulo-1"></a>\n', encoding="utf-8")
    (norma_con / "texto-oficial.md").write_text("# Texto Oficial\n", encoding="utf-8")
    (norma_con / "analisis.md").write_text("# Analisis\n", encoding="utf-8")

    (norma_sin / "vigente.md").write_text('<a id="articulo-1"></a>\n', encoding="utf-8")

    def _make_meta(doc_id: str, rel_vigente: str) -> dict:
        return {
            "id": doc_id,
            "nombre": f"Norma {doc_id}",
            "tipo": "ley",
            "organismo_emisor": "SII",
            "fuente": "BCN Ley Chile",
            "fuente_oficial_url": "https://www.bcn.cl/leychile/navegar?idNorma=1",
            "fecha_consulta": "2026-11-28",
            "vigencia_desde": "2025-01-01",
            "vigencia_hasta": None,
            "estado": "vigente",
            "version_normativa": "Texto vigente 2026",
            "hash_sha256": "a" * 64,
            "snapshot_path": rel_vigente,
            "advertencia": "Copia referencial para pruebas unitarias.",
            "tributos": ["iva"],
            "articulos_clave": [
                {"numero": "1", "titulo": "Objeto", "relevancia": "alta"}
            ],
        }

    (norma_con / "meta.json").write_text(
        json.dumps(_make_meta("norma-con-extras", "normativa/iva/norma-con-extras/vigente.md")),
        encoding="utf-8",
    )
    (norma_sin / "meta.json").write_text(
        json.dumps(_make_meta("norma-sin-extras", "normativa/iva/norma-sin-extras/vigente.md")),
        encoding="utf-8",
    )

    schema_dir = tmp_path / "schemas"
    schema_dir.mkdir()
    schema_src = (REPO_ROOT / "schemas" / "meta.schema.json").read_text(encoding="utf-8")
    (schema_dir / "meta.schema.json").write_text(schema_src, encoding="utf-8")

    monkeypatch.setattr(build_indices, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(build_indices, "NORMATIVA_DIR", tmp_path / "normativa")
    monkeypatch.setattr(build_indices, "SCHEMA_FILE", schema_dir / "meta.schema.json")

    docs = build_indices.recolectar_documentos()
    metadata = build_indices.generar_metadata_completo(docs)
    by_id = {entry["id"]: entry for entry in metadata["documentos"]}

    assert by_id["norma-con-extras"]["texto_oficial_md"] == (
        "normativa/iva/norma-con-extras/texto-oficial.md"
    )
    assert by_id["norma-con-extras"]["analisis_md"] == (
        "normativa/iva/norma-con-extras/analisis.md"
    )
    assert by_id["norma-sin-extras"]["texto_oficial_md"] is None
    assert by_id["norma-sin-extras"]["analisis_md"] is None
