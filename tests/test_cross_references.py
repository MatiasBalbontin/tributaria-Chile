"""
tests/test_cross_references.py
Valida la integridad de las referencias cruzadas y anclas de artículos en vigente.md
"""

import json
import re
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = REPO_ROOT / "index"
CROSS_REF_FILE = INDEX_DIR / "cross-references.json"


@pytest.fixture(scope="module")
def cross_references():
    assert CROSS_REF_FILE.exists(), f"Falta {CROSS_REF_FILE}"
    with open(CROSS_REF_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def test_cross_references_loaded(cross_references):
    """Verifica que el archivo de referencias cruzadas contenga artículos indexados"""
    assert isinstance(cross_references, dict)
    assert len(cross_references) >= 30, f"Se esperaban al menos 30 referencias, encontradas {len(cross_references)}"


def test_each_reference_structure(cross_references):
    """Verifica que cada entrada tenga los campos requeridos y estructura válida"""
    required_fields = [
        "id_documento", "norma", "numero_articulo", "titulo",
        "relevancia", "path", "url_oficial", "source_url",
        "snapshot_hash", "fecha_consulta"
    ]
    for key, item in cross_references.items():
        for field in required_fields:
            assert field in item, f"Campo '{field}' faltante en referencia '{key}'"
        assert item["relevancia"] in ["alta", "media", "baja"], f"Relevancia inválida en '{key}'"
        assert item["path"], f"'path' vacío en '{key}'"


def test_paths_and_anchors_exist_in_vigente_md(cross_references):
    """Verifica que cada archivo y ancla #articulo-X especificado en 'path' exista en el repositorio y en vigente.md"""
    for key, item in cross_references.items():
        path_str = item["path"]
        assert "#" in path_str, f"El path '{path_str}' en '{key}' no contiene ancla (#articulo-X)"
        rel_file, anchor = path_str.split("#", 1)

        file_path = REPO_ROOT / rel_file
        assert file_path.exists(), f"El archivo '{rel_file}' referenciado en '{key}' no existe en el repositorio"

        content = file_path.read_text(encoding="utf-8")
        num = item["numero_articulo"]
        
        # Patrones admitidos para resolución de anclas
        anchor_patterns = [
            f'id="{anchor}"',
            f'name="{anchor}"',
            f'#{anchor}',
            f'id="articulo-{num}"',
            f'name="articulo-{num}"',
            f'### Artículo {num}',
            f'### Artículos {num}',
            f'### <a id="articulo-{num}">'
        ]
        
        found = any(p.lower() in content.lower() for p in anchor_patterns)
        assert found, f"Ancla '{anchor}' (artículo {num}) no encontrada en '{rel_file}' para '{key}'"


def test_related_cross_references_consistency(cross_references):
    """Verifica que todas las relaciones cruzadas ('relacionado_con') apunten a claves válidas"""
    for key, item in cross_references.items():
        if "relacionado_con" in item:
            assert isinstance(item["relacionado_con"], list)
            for rel_key in item["relacionado_con"]:
                assert rel_key in cross_references, f"Clave relacionada '{rel_key}' en '{key}' no existe en cross-references"
