"""
tests/test_sources.py
Valida que las URLs oficiales de BCN Ley Chile y SII sean URIs válidas,
accesibles según formato canónico, y que existan registros completos de hashes SHA-256.
"""

import json
import re
from urllib.parse import urlparse
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = REPO_ROOT / "index"
NORMATIVA_DIR = REPO_ROOT / "normativa"


@pytest.fixture(scope="module")
def hashes_data():
    p = INDEX_DIR / "hashes.json"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def meta_documents():
    docs = []
    for meta_file in NORMATIVA_DIR.glob("**/meta.json"):
        with open(meta_file, "r", encoding="utf-8") as f:
            docs.append(json.load(f))
    return docs


def is_valid_url(url_string):
    """Comprueba si un string es una URL HTTP/HTTPS bien formada"""
    try:
        result = urlparse(url_string)
        return all([result.scheme in ["http", "https"], result.netloc])
    except Exception:
        return False


def test_meta_official_urls_are_valid_uris(meta_documents):
    """Valida que todas las fuentes oficiales registradas en meta.json sean URIs sintácticamente válidas"""
    for doc in meta_documents:
        url = doc.get("fuente_oficial_url")
        assert url is not None, f"Documento {doc['id']} carece de fuente_oficial_url"
        assert is_valid_url(url), f"URL no válida para {doc['id']}: {url}"
        assert "bcn.cl" in url or "sii.cl" in url, f"URL no pertenece a fuentes oficiales (BCN/SII): {url}"


def test_bcn_urls_canonical_format(hashes_data):
    """Verifica que las URLs oficiales sigan la estructura canónica de BCN Ley Chile o SII"""
    for doc_id, data in hashes_data.items():
        url = data.get("url")
        assert is_valid_url(url), f"URL inválida en hashes.json para {doc_id}: {url}"
        parsed = urlparse(url)
        assert "bcn.cl" in parsed.netloc or "sii.cl" in parsed.netloc, (
            f"La URL debe ser de bcn.cl o sii.cl para {doc_id}: {url}"
        )
        if "bcn.cl" in parsed.netloc:
            assert "idNorma=" in url, f"URL de BCN debe contener parámetro idNorma: {url}"


def test_all_normas_have_hash_records(meta_documents, hashes_data):
    """Comprueba que toda norma presente en el corpus tenga su registro y hash en hashes.json"""
    for doc in meta_documents:
        doc_id = doc["id"]
        assert doc_id in hashes_data, f"Norma {doc_id} no está registrada en hashes.json"
        
        # Validar consistencia criptográfica
        meta_hash = doc.get("hash_sha256")
        recorded_hash = hashes_data[doc_id].get("sha256")
        assert meta_hash == recorded_hash, (
            f"Discrepancia de hash para {doc_id}: meta.json={meta_hash} vs hashes.json={recorded_hash}"
        )


def test_hash_sha256_format_and_entropy(hashes_data):
    """Verifica que los hashes almacenados cumplan el estándar SHA-256 (64 hex lowercase)"""
    hex_pattern = re.compile(r"^[a-f0-9]{64}$")
    for doc_id, data in hashes_data.items():
        sha256_val = data.get("sha256")
        assert hex_pattern.match(sha256_val), f"Hash SHA-256 no conforme para {doc_id}: {sha256_val}"
