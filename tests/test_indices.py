"""
tests/test_indices.py
Valida la estructura, completitud y consistencia relacional de todos los índices generados:
- index/por-tributo.json
- index/cross-references.json
- index/metadata-completo.json
- index/hashes.json
"""

import json
import re
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = REPO_ROOT / "index"


@pytest.fixture(scope="module")
def por_tributo():
    p = INDEX_DIR / "por-tributo.json"
    assert p.exists(), f"Falta {p}"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def cross_references():
    p = INDEX_DIR / "cross-references.json"
    assert p.exists(), f"Falta {p}"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def metadata_completo():
    p = INDEX_DIR / "metadata-completo.json"
    assert p.exists(), f"Falta {p}"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def hashes_data():
    p = INDEX_DIR / "hashes.json"
    assert p.exists(), f"Falta {p}"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def test_por_tributo_structure(por_tributo):
    """Verifica que por-tributo.json contenga las categorías tributarias principales y documentos bien formateados"""
    categorias_esperadas = ["impuesto-renta", "iva", "cumplimiento"]
    for cat in categorias_esperadas:
        assert cat in por_tributo, f"Categoría esperada '{cat}' no encontrada en por-tributo.json"
        assert len(por_tributo[cat]) > 0, f"Categoría '{cat}' no contiene documentos"

    campos_doc = [
        "id", "nombre", "descripcion", "fuente", "organismo_emisor",
        "vigencia", "fecha_ultima_actualizacion", "articulos",
        "tributos", "path", "url_oficial", "source_url", "snapshot_hash"
    ]
    for cat, docs in por_tributo.items():
        for doc in docs:
            for campo in campos_doc:
                assert campo in doc, f"Campo '{campo}' faltante en doc '{doc.get('id')}' bajo '{cat}'"
            assert isinstance(doc["articulos"], list) and len(doc["articulos"]) > 0
            assert isinstance(doc["tributos"], list) and len(doc["tributos"]) > 0


def test_cross_references_index_validity(cross_references):
    """Verifica que cross-references.json tenga artículos válidos, claves consistentes y anclas"""
    assert len(cross_references) >= 30
    for key, val in cross_references.items():
        assert key.startswith("art-"), f"Clave '{key}' no sigue la convención 'art-X-norma'"
        assert val["id_documento"], f"id_documento vacío en {key}"
        assert val["numero_articulo"], f"numero_articulo vacío en {key}"
        assert val["path"], f"path vacío en {key}"
        assert "#articulo-" in val["path"], f"path en {key} debe contener ancla #articulo-"
        assert re.match(r"^[a-f0-9]{64}$", val["snapshot_hash"]), f"Hash inválido en {key}"


def test_metadata_completo_structure(metadata_completo):
    """Verifica la coherencia de metadata-completo.json con los documentos del corpus"""
    assert "total_documentos" in metadata_completo
    assert metadata_completo["total_documentos"] >= 4
    assert "documentos" in metadata_completo
    assert len(metadata_completo["documentos"]) == metadata_completo["total_documentos"]

    campos_doc = [
        "id", "nombre", "tipo", "organismo_emisor", "año_vigencia",
        "vigencia_desde", "estado", "fecha_consulta", "version_normativa",
        "hash_sha256", "path", "vigente_md", "snapshot_path",
        "fuente_oficial_url", "url_canonica_bcn", "advertencia",
        "total_articulos_clave"
    ]
    for doc in metadata_completo["documentos"]:
        for campo in campos_doc:
            assert campo in doc, f"Campo '{campo}' faltante en documento '{doc.get('id')}' en metadata-completo"
        assert re.match(r"^[a-f0-9]{64}$", doc["hash_sha256"]), f"Hash SHA-256 inválido para {doc['id']}"


def test_hashes_json_structure(hashes_data, metadata_completo):
    """Verifica que hashes.json registre todas las normas con hash sha256 y timestamp de verificación"""
    doc_ids_metadata = {d["id"] for d in metadata_completo["documentos"]}
    for doc_id in doc_ids_metadata:
        assert doc_id in hashes_data, f"Documento '{doc_id}' no está registrado en hashes.json"
        entry = hashes_data[doc_id]
        assert "url" in entry and entry["url"].startswith("http")
        assert "sha256" in entry and re.match(r"^[a-f0-9]{64}$", entry["sha256"])
        assert "ultima_verificacion" in entry


def test_relational_consistency_across_indices(por_tributo, cross_references, metadata_completo, hashes_data):
    """Verifica la consistencia cruzada entre los 4 índices generados"""
    doc_ids_meta = {d["id"]: d for d in metadata_completo["documentos"]}

    # Todos los docs en por-tributo existen en metadata-completo y comparten hash
    for cat, docs in por_tributo.items():
        for doc in docs:
            doc_id = doc["id"]
            assert doc_id in doc_ids_meta, f"Doc '{doc_id}' en por-tributo no está en metadata-completo"
            assert doc["snapshot_hash"] == doc_ids_meta[doc_id]["hash_sha256"]
            assert doc_id in hashes_data
            assert doc["snapshot_hash"] == hashes_data[doc_id]["sha256"]

    # Todos los artículos en cross-references pertenecen a un doc existente
    for key, ref in cross_references.items():
        doc_id = ref["id_documento"]
        assert doc_id in doc_ids_meta, f"Doc '{doc_id}' referenciado en '{key}' no existe en metadata-completo"
        assert ref["snapshot_hash"] == doc_ids_meta[doc_id]["hash_sha256"]
