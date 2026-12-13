"""
tests/test_corpus.py
Suite de pruebas automatizadas para validación de integridad del corpus normativo,
conformidad con JSON Schema v2 y consistencia de índices generados.
"""

import json
import pytest
import yaml
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMATIVA_DIR = REPO_ROOT / "normativa"
SCHEMAS_DIR = REPO_ROOT / "schemas"
INDEX_DIR = REPO_ROOT / "index"
SCRIPTS_DIR = REPO_ROOT / "scripts"


@pytest.fixture(scope="module")
def meta_schema():
    schema_path = SCHEMAS_DIR / "meta.schema.json"
    assert schema_path.exists(), f"El archivo de esquema no existe: {schema_path}"
    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_all_meta_files():
    return list(NORMATIVA_DIR.glob("**/meta.json"))


def test_meta_files_exist():
    """Verifica que existan archivos meta.json en el corpus"""
    meta_files = get_all_meta_files()
    assert len(meta_files) >= 4, f"Se esperaban al menos 4 normas en el corpus, encontradas: {len(meta_files)}"


@pytest.mark.parametrize("meta_file", get_all_meta_files(), ids=lambda p: p.parent.name)
def test_meta_schema_compliance(meta_file, meta_schema):
    """Valida cada archivo meta.json contra schemas/meta.schema.json (Schema v2)"""
    import jsonschema
    with open(meta_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validar contra JSON Schema formal
    jsonschema.validate(instance=data, schema=meta_schema)

    # Validaciones semánticas adicionales
    assert data["id"] == meta_file.parent.name, f"ID '{data['id']}' no coincide con nombre del directorio"
    vigente_md = meta_file.parent / "vigente.md"
    assert vigente_md.exists(), f"Falta archivo de texto vigente.md para {data['id']}"


def test_indices_exist_and_valid():
    """Comprueba la existencia y sintaxis de todos los índices JSON generados"""
    indices = [
        "por-tributo.json",
        "cross-references.json",
        "metadata-completo.json",
        "hashes.json",
    ]
    for filename in indices:
        index_file = INDEX_DIR / filename
        assert index_file.exists(), f"Índice faltante: {filename}"
        with open(index_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            assert data is not None, f"Contenido nulo en {filename}"
            if isinstance(data, (dict, list)):
                assert len(data) > 0, f"Índice vacío: {filename}"


def test_config_yaml_valid():
    """Valida la sintaxis del archivo de configuración del sistema de monitoreo"""
    config_path = SCRIPTS_DIR / "config.yaml"
    assert config_path.exists(), "Falta archivo de configuración scripts/config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    assert "sources" in config
    assert "BCN_Leyes" in config["sources"]
    assert "endpoints" in config["sources"]["BCN_Leyes"]
    assert len(config["sources"]["BCN_Leyes"]["endpoints"]) >= 4
