"""
tests/test_evals.py
Valida la integridad del Golden Set (50 casos) y las funciones principales del arnés de evaluación.
"""

import json
from pathlib import Path
import pytest
from evals.eval_harness import (
    load_golden_set,
    evaluate_citation,
    evaluate_abstention,
    evaluate_recency,
    evaluate_disclaimer,
    run_evaluation,
    generate_baseline_response
)

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_SET_PATH = REPO_ROOT / "evals" / "golden-set.jsonl"


def test_golden_set_file_exists():
    """Verifica que el archivo golden-set.jsonl exista"""
    assert GOLDEN_SET_PATH.exists(), f"No existe {GOLDEN_SET_PATH}"


def test_golden_set_case_count_and_weights():
    """Valida que el Golden Set contenga exactamente 50 casos según la ponderación acordada"""
    cases = load_golden_set(GOLDEN_SET_PATH)
    assert len(cases) == 50, f"Se esperaban exactamente 50 casos, encontrados {len(cases)}"

    counts = {}
    for c in cases:
        cat = c["categoria"]
        counts[cat] = counts.get(cat, 0) + 1

    assert counts.get("impuesto-renta", 0) == 20, f"LIR debe tener 20 casos (40%), tiene {counts.get('impuesto-renta')}"
    assert counts.get("cumplimiento", 0) == 13, f"Cumplimiento/CT debe tener 13 casos (25%), tiene {counts.get('cumplimiento')}"
    assert counts.get("iva", 0) == 10, f"IVA debe tener 10 casos (20%), tiene {counts.get('iva')}"
    assert counts.get("sociedades-anonimas", 0) == 7, f"SA debe tener 7 casos (15%), tiene {counts.get('sociedades-anonimas')}"


def test_golden_set_case_schema():
    """Verifica que cada caso posea todos los atributos requeridos y no vacíos"""
    cases = load_golden_set(GOLDEN_SET_PATH)
    required_keys = [
        "id", "categoria", "pregunta", "norma_esperada",
        "articulos_requeridos", "respuesta_referencial", "criterio_abstencion"
    ]
    seen_ids = set()
    for case in cases:
        for k in required_keys:
            assert k in case, f"Falta clave '{k}' en caso: {case}"
        assert case["id"] not in seen_ids, f"ID duplicado: {case['id']}"
        seen_ids.add(case["id"])
        assert isinstance(case["articulos_requeridos"], list)
        assert isinstance(case["criterio_abstencion"], bool)
        assert len(case["pregunta"]) > 10
        assert len(case["respuesta_referencial"]) > 10


def test_eval_harness_baseline_execution():
    """Verifica que el arnés evalúe correctamente la respuesta sintética baseline alcanzando >= 95%"""
    cases = load_golden_set(GOLDEN_SET_PATH)
    responses = {c["id"]: generate_baseline_response(c) for c in cases}
    summary = run_evaluation(cases, responses)
    assert summary["overall_score"] >= 95.0, f"El score del baseline ({summary['overall_score']}) fue menor al 95%"
    assert summary["metricas"]["citacion_normativa_pct"] >= 95.0
    assert summary["metricas"]["abstencion_segura_pct"] == 100.0
    assert summary["metricas"]["disclaimer_legal_pct"] == 100.0
