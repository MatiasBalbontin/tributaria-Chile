# Registro de Cambios (Changelog)

Todos los cambios notables en el proyecto **tributaria-Chile** serán documentados en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/) y este proyecto adhiere a [Semantic Versioning (SemVer)](https://semver.org/spec/v2.0.0.html).

---

## [3.1.0] - 2026-12-13

### Security
- Endurecimiento del servidor MCP (`integrations/mcp-server/server.py`): reemplazo de `importlib` dinámico por registro estático `_ALLOWED_RULE_FUNCTIONS` y whitelist `_ALLOWED_RULE_MODULES`.
- Validación estricta de rutas (`_resolve_safe_path`) contra whitelist (`normativa/`, `index/`, `data/`, `monitoring/`, `rules/`) rechazando `..`, `~`, bytes nulos y symlinks externos.
- Sanitización de tipos, rangos y formatos en las 11 herramientas MCP, rate limiting por sesión (`_check_rate_limit`) y cierre fail-closed ante errores de estado no recuperables.
- Actualización de `SECURITY.md` con la sección "Modelo de amenazas del servidor MCP".

### Performance
- Caché en memoria thread-safe en `TemporalEngine` (`temporal/engine.py`) con TTL, intervalo de chequeo `stat` e invalidación automática por SHA-256 de archivos fuente e `index/hashes.json`.
- Singleton thread-safe de `TaxKnowledgeGraph` y caché de lectura JSON en `TaxMCPServer`.
- Benchmark reproducible en `benchmarks/perf/bench_mcp.py` (`consultar_vigencia` 129.67x, `obtener_tasa_idpc` 165.2x en p50).

### Refactor
- Centralización de configuración en `config/settings.py` (`CorpusPaths`, `OperationalSettings`, `Settings`) con dataclasses validadas.
- Eliminación de rutas relativas y fechas fijas en código (`temporal/engine.py`, `integrations/mcp-server/server.py`, `agents/coordinador/coordinator.py`, `rules/renta/calculadora_renta.py`, `integrations/sdk/tributaria_client.py`, `integrations/api/app.py`, `benchmarks/taxbench-cl/runner.py`, `scripts/build_indices.py`) e inyección por constructor.
- Jerarquía de excepciones tipadas en `utils/exceptions.py` mapeadas a códigos JSON-RPC 2.0 y logging estructurado JSON en `utils/logging_config.py` sin exposición de consultas de usuario.

### Tests
- Auditoría de los 11 archivos de pruebas existentes y adición de suites de seguridad, configuración, excepciones/logging, rendimiento y cobertura MCP (`131 passed`, cobertura total `84.42%` en `temporal/`, `rules/`, `integrations/mcp-server/`).
- Actualización de `.github/workflows/validate-corpus.yml` con matriz Python `3.10–3.12`, umbral de cobertura `>= 80%` y publicación de artefacto `coverage.xml`.
- Adición de `pytest-cov` en `requirements.txt` / `pyproject.toml`, actualización de `Makefile` y badge de cobertura en `README.md`.

### Docs
- Creación de `docs/CONFIGURACION.md` y `docs/INFORME-MITIGACION.md`.
- Creación de `docs/ROADMAP-CORPUS.md` con investigación verificada contra fuentes oficiales (BCN Ley Chile, SII, TTA, Diario Oficial) y preparación de `schemas/meta.schema.json` y `scripts/monitor-normativa.py` (sin ingesta de texto legal).

## [3.0.0] - 2026-12-13

### Added
- **Fase 1 — Corrección Normativa y Motor Temporal:**
  - Incorporación de `temporal/engine.py` (`TemporalEngine`) para resolución histórica de vigencias normativas (`consultar_vigencia`) y tasas IDPC por año comercial (`obtener_tasa_idpc`) sobre `temporal/vigencias/registro-vigencias.json` y `data/tasas/tasas-idpc-pro-pyme.json`.
  - Corrección y saneamiento del corpus normativo vigente y de sus referencias temporales.
- **Fase 2 — Pipelines de Ingesta y Extracción:**
  - Módulos en `pipelines/` para ingesta estructurada, validación y normalización de fuentes oficiales (BCN - Ley Chile y SII).
- **Fase 3 — Conocimiento Estructurado, GraphRAG y Agentes:**
  - Grafo de conocimiento tributario (`knowledge/grafo/tax_graph.py` — `TaxKnowledgeGraph`) y recuperación híbrida (`knowledge/retrieval/hybrid_search.py` — `HybridTaxRetriever`).
  - Arquitectura multiagente en `agents/` con `TaxCoordinatorAgent` (`agents/coordinador/coordinator.py`) y `TaxVerifierAgent` (`agents/verificador/verifier.py`) con verificación de citas y descargo legal obligatorio (`MANDATORY_DISCLAIMER`).
- **Fase 4 — Calculadoras Deterministas, Benchmark e Integraciones:**
  - Motor de cálculo determinista en `rules/` (`rules.iva`, `rules.renta`, `rules.cumplimiento`) para IVA, Art. 27 bis, IDPC, gastos rechazados, PPM, comparación de regímenes (14 A, 14 D N° 3, 14 D N° 8), prescripción y reajustes/intereses del Código Tributario.
  - Suite de evaluación `benchmarks/taxbench-cl/` (`runner.py`) para validar precisión normativa y matemática.
  - Servidor MCP JSON-RPC 2.0 en `integrations/mcp-server/server.py` (`TaxMCPServer`) con 11 herramientas tributarias chilenas y SDK en `integrations/sdk/`.
- **Fase 5 — Documentación Raíz y Empaquetado:**
  - Guía operacional para agentes de IA en `AGENTS.md` e índice estándar en `llms.txt`.
  - Actualización de `pyproject.toml` a versión `3.0.0` con empaquetado completo de módulos y actualización de `README.md`.

## [1.0.0] - 2026-11-28

### Added
- **Marco de Doble Licenciamiento Formal (Mitigación H6):**
  - Actualización de `LICENSE` delimitando la licencia MIT de manera estricta al software, scripts de indexación, utilitarios de parsing y flujos de trabajo de CI/CD.
  - Creación de `LICENSE-CONTENT` con el texto íntegro de la licencia **Creative Commons Atribución 4.0 Internacional (CC BY 4.0)** aplicable a la compilación estructurada de normas, metadatos JSON, catálogos relacionales y documentación analítica.
  - Creación de `NOTICE` con atribución canónica a la Biblioteca del Congreso Nacional de Chile (BCN - Ley Chile), Diario Oficial y Servicio de Impuestos Internos (SII), sustentado en el régimen de libre uso de actos oficiales del Art. 8° de la Ley N° 17.336 de Propiedad Intelectual, y descargo expreso de responsabilidad jurídica y tributaria.
- **Gobernanza y Gestión de Comunidad Abierta (Mitigación H8):**
  - Implementación de `SECURITY.md` con política formal de reporte de vulnerabilidades, SLA de respuesta garantizado en 48 horas, alcance técnico (scripts, schemas, CI) y protocolo de divulgación coordinada.
  - Implementación de `CODEOWNERS` para asignación explícita de revisiones obligatorias sobre `/normativa/`, `/schemas/`, `/scripts/`, `/.github/workflows/`, `/index/` y `/monitoring/`.
  - Implementación de `CONTRIBUTING.md` con lineamientos exhaustivos para colaboradores: estándar Conventional Commits, sintaxis obligatoria de anclas para artículos `#articulo-X`, validación contra JSON Schema y comprobación local previa.
  - Creación de plantillas estructuradas de Issues en `.github/ISSUE_TEMPLATE/`:
    - `normativa_update.md`: para seguimiento de modificaciones legales, reformas tributarias y circulares del SII.
    - `bug_report.md`: para incidencias en scripts de indexación, esquemas o workflows de CI.
  - Creación de plantilla obligatoria para Pull Requests en `.github/pull_request_template.md` con checklist doble (jurídico-normativo y técnico).
- **Corpus Normativo Canónico Vigente:**
  - Decreto Ley N° 824 de 1974 (Ley sobre Impuesto a la Renta - LIR).
  - Decreto Ley N° 825 de 1974 (Ley sobre Impuesto a las Ventas y Servicios - IVA).
  - Decreto Ley N° 830 de 1974 (Código Tributario).
  - Ley N° 18.046 de 1981 (Ley sobre Sociedades Anónimas).
- **Esquemas y Automatización de Índices:**
  - Definición formal de JSON Schema en `schemas/meta.schema.json` para validación estricta de cada `meta.json`.
  - Script generador de índices cruzados `scripts/build_indices.py` que produce `index/por-tributo.json`, `index/cross-references.json` y `index/metadata-completo.json`.
  - Registro criptográfico de integridad SHA-256 en `index/hashes.json`.
- **Integración Continua y Monitoreo Programado:**
  - Workflow `.github/workflows/validate-corpus.yml` para validación automática de metadatos y consistencia referencial en cada Pull Request.
  - Workflow `.github/workflows/monitor-normativa.yml` para detección semanal de cambios normativos en fuentes oficiales BCN.
- **Monitoreo de Vigencias y Transición:**
  - Informes de vigencias en `monitoring/vigencias-2024.md`, `monitoring/vigencias-2025.md` y proyecciones forward-looking `monitoring/vigencias-proximas-2026-2027.md` con análisis de la Ley N° 21.713 de Cumplimiento de las Obligaciones Tributarias.
- **Documentación Técnica de Integración:**
  - Guía `docs/USAR-NORMA-CHILE.md` para consumo del corpus por agentes de Inteligencia Artificial y LLMs.
