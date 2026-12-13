.PHONY: help install test build-indices eval check-all clean

PYTHON ?= python

help:
	@echo "Comandos disponibles en tributaria-Chile:"
	@echo "  make install        - Instala dependencias necesarias (pip install -r requirements.txt)"
	@echo "  make test           - Ejecuta suite completa de pruebas unitarias (pytest tests/)"
	@echo "  make build-indices  - Regenera y valida índices estructurados (por-tributo, cross-ref, metadata)"
	@echo "  make eval           - Ejecuta arnés de evaluación de IA con Golden Set (evals/eval_harness.py)"
	@echo "  make check-all      - Ejecuta ciclo completo: build-indices -> test -> eval"
	@echo "  make clean          - Limpia cachés de python y artefactos temporales"

install:
	$(PYTHON) -m pip install -r requirements.txt

test:
	$(PYTHON) -m pytest tests/ -v --cov=temporal --cov=rules --cov=integrations/mcp-server --cov-report=term-missing --cov-fail-under=80

build-indices:
	$(PYTHON) scripts/build_indices.py

eval:
	$(PYTHON) evals/eval_harness.py --baseline --threshold 85.0

check-all: build-indices test eval
	@echo ">>> Todos los chequeos (indices, tests, eval) pasaron exitosamente. <<<"

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
