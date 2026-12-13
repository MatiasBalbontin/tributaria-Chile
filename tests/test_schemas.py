"""
tests/test_schemas.py
Valida formalmente con jsonschema que todos los meta.json en normativa/
cumplen estrictamente con el esquema schemas/meta.schema.json (Schema v2 - Draft-07).
"""

import json
import copy
from pathlib import Path
import pytest
import jsonschema

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMATIVA_DIR = REPO_ROOT / "normativa"
SCHEMA_FILE = REPO_ROOT / "schemas" / "meta.schema.json"


@pytest.fixture(scope="module")
def meta_schema():
    assert SCHEMA_FILE.exists(), f"Falta archivo de esquema {SCHEMA_FILE}"
    with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
        schema = json.load(f)
    # Validar que el esquema en sí mismo sea válido Draft-07
    jsonschema.Draft7Validator.check_schema(schema)
    return schema


def get_meta_files():
    files = list(NORMATIVA_DIR.glob("**/meta.json"))
    assert len(files) >= 4, f"Se esperaban al menos 4 archivos meta.json, encontrados {len(files)}"
    return files


@pytest.mark.parametrize("meta_file", get_meta_files(), ids=lambda p: p.parent.name)
def test_meta_json_conforms_to_schema(meta_file, meta_schema):
    """Verifica que cada meta.json cumpla el esquema JSON Schema Draft-07 sin errores"""
    with open(meta_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Debe validar sin excepciones
    validator = jsonschema.Draft7Validator(meta_schema)
    errors = list(validator.iter_errors(data))
    if errors:
        error_msgs = "\n".join([f"- {e.json_path}: {e.message}" for e in errors])
        pytest.fail(f"Errores de validación de esquema en {meta_file.name} ({meta_file.parent.name}):\n{error_msgs}")


def test_schema_rejects_missing_required_fields(meta_schema):
    """Verifica que el validador rechace datos que carecen de campos obligatorios"""
    sample_meta_file = get_meta_files()[0]
    with open(sample_meta_file, "r", encoding="utf-8") as f:
        valid_data = json.load(f)

    for required_prop in meta_schema.get("required", []):
        invalid_data = copy.deepcopy(valid_data)
        del invalid_data[required_prop]
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(instance=invalid_data, schema=meta_schema)


def test_schema_rejects_invalid_hash_format(meta_schema):
    """Verifica que el validador rechace hashes SHA-256 no válidos (distintos de 64 caracteres hex)"""
    sample_meta_file = get_meta_files()[0]
    with open(sample_meta_file, "r", encoding="utf-8") as f:
        invalid_data = json.load(f)

    invalid_data["hash_sha256"] = "invalid_hash_string"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_data, schema=meta_schema)


def test_schema_rejects_invalid_date_format(meta_schema):
    """Verifica que el validador rechace fechas que no cumplan el formato ISO YYYY-MM-DD"""
    sample_meta_file = get_meta_files()[0]
    with open(sample_meta_file, "r", encoding="utf-8") as f:
        invalid_data = json.load(f)

    invalid_data["fecha_consulta"] = "28/11/2026"  # formato no ISO
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_data, schema=meta_schema)
