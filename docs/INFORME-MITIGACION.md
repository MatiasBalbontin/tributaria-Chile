# Informe Integrador de Mitigación Técnica (v3.1.0)

**Fecha:** 2026-12-13  
**Repositorio:** `tributaria-Chile`  
**Alcance:** Mitigación de las 6 debilidades técnicas identificadas en la auditoría previa, preservando íntegramente el contenido normativo validado y la doble licencia (MIT software / CC BY 4.0 contenidos).

---

## 1. Resumen por Tarea

### Tarea 1 — Endurecer la seguridad del servidor MCP
- **Problema original:** El servidor MCP utilizaba `importlib.import_module` / `getattr` dinámico, leía rutas sin validación contra traversal ni symlinks externos, carecía de sanitización estricta de parámetros y no aplicaba rate limiting ni cierre controlado.
- **Solución implementada:**
  - `integrations/mcp-server/server.py`: registro estático `_ALLOWED_RULE_FUNCTIONS` y whitelist `_ALLOWED_RULE_MODULES`; validación `_resolve_safe_path()` con `Path.resolve()` sobre `normativa/`, `index/`, `data/`, `monitoring/`, `rules/`; sanitizadores `_sanitize_str`, `_sanitize_int`, `_sanitize_float` en las 11 herramientas; rate limiting por sesión (`_check_rate_limit`); cierre fail-closed (`close()`).
  - `SECURITY.md`: nueva sección *Modelo de amenazas del servidor MCP*.
  - `tests/test_mcp_security.py`: pruebas de path traversal (`../../etc/passwd`, `~/.ssh`), inyección de módulos, parámetros mal tipados (`-32602`), rate limit (`-32029`) y cierre por estado fatal (`-32000`).
- **Métricas antes / después:**
  - Vectores bloqueados: 0/4 -> 4/4 categorías críticas bloqueadas con respuesta JSON-RPC controlada (`-32602`, `-32029`, `-32000`).
- **Riesgo residual y seguimiento:** El rate limiting en memoria es por proceso/sesión; en despliegues multi-worker tras proxy inverso se recomienda complementarlo con limitación en API Gateway o Redis.

---

### Tarea 2 — Optimizar rendimiento
- **Problema original:** `TemporalEngine` recargaba y parseaba archivos JSON desde disco en cada llamada a `consultar_vigencia` y `obtener_tasa_idpc`, y `TaxMCPServer` no compartía una instancia singleton thread-safe de `TaxKnowledgeGraph`.
- **Solución implementada:**
  - `temporal/engine.py`: caché en memoria thread-safe (`threading.RLock`) para JSON y resultados, con invalidación automática por SHA-256 de archivos fuente e `index/hashes.json`.
  - `integrations/mcp-server/server.py`: singleton thread-safe de `TaxKnowledgeGraph` por `repo_root` y caché de lectura JSON en `_read_json`.
  - `benchmarks/perf/bench_mcp.py` y `benchmarks/perf/results.json`: suite reproducible de latencia p50/p95 para `TemporalEngine` y las 11 herramientas MCP.
  - `tests/test_performance_cache.py`: verificación de invalidación por `index/hashes.json`, singleton y concurrencia multi-hilo.
- **Métricas antes / después (`benchmarks/perf/results.json`):**
  - `TemporalEngine.consultar_vigencia` p50: `0.3501 ms` -> `0.0027 ms` (**129.67x** mejora; p95: `0.4297 ms` -> `0.0029 ms`).
  - `TemporalEngine.obtener_tasa_idpc` p50: `0.3304 ms` -> `0.0020 ms` (**165.2x** mejora; p95: `0.3846 ms` -> `0.0022 ms`).
  - Herramientas MCP destacadas en p50: `calcular_impuesto` (`0.3818 ms` -> `0.0245 ms`, **17.89x**), `verificar_cita` (`0.3913 ms` -> `0.0247 ms`, **15.84x**), `comparar_regimenes` (`0.4312 ms` -> `0.0345 ms`, **12.5x**), `analizar_cumplimiento` (`2.8267 ms` -> `0.5760 ms`, **4.91x**).
- **Riesgo residual y seguimiento:** La caché es local al proceso; ante escrituras externas simultáneas muy frecuentes (<50 ms) puede observarse una ventana máxima de 50 ms antes de re-stat.

---

### Tarea 3 — Eliminar rigidez: configuración centralizada
- **Problema original:** Existían rutas relativas hardcodeadas, fechas fijas (`"2026-12-13"`, `"2026-11-28"`) y años fijos (`2025`, `2026`, `(2025, 2026, 2027)`) dispersos en lógica Python.
- **Solución implementada:**
  - `config/settings.py` y `config/__init__.py`: dataclasses validadas `CorpusPaths`, `OperationalSettings` y `Settings` con carga opcional de `scripts/config.yaml` y soporte `TRIBUTARIA_CHILE_ROOT`.
  - Inyección por constructor en `TemporalEngine` (`temporal/engine.py`) y `TaxMCPServer` (`integrations/mcp-server/server.py`), y reemplazo de fechas/años fijos en `agents/coordinador/coordinator.py`, `benchmarks/taxbench-cl/runner.py`, `integrations/api/app.py`, `integrations/sdk/tributaria_client.py`, `rules/renta/calculadora_renta.py` y `scripts/build_indices.py`.
  - `docs/CONFIGURACION.md` y `tests/test_config_settings.py`.
- **Métricas antes / después:**
  - Coincidencias de años fijos `202[5-9]` en lógica Python no-test: >25 ocurrencias -> 0 en lógica de negocio (solo fallback de nombre de archivo de monitoreo y referencia a `norma_id` de dato).
  - Ejecución verificada desde directorio alternativo (`tmp_path`) cambiando únicamente `Settings`.
- **Riesgo residual y seguimiento:** Las pruebas de regresión existentes conservan fechas históricas explícitas como casos de prueba deterministas (comportamiento esperado).

---

### Tarea 4 — Manejo de errores y logging profesional
- **Problema original:** Uso extendido de `raise ValueError` / `TypeError` genéricos, ausencia de validación ISO estricta en todas las entradas de fecha y falta de logging estructurado JSON con resguardo de privacidad.
- **Solución implementada:**
  - `utils/exceptions.py`: jerarquía `TributariaChileError` (`ParametroInvalidoError`, `FechaInvalidaError`, `RegimenInvalidoError`, `AccesoRutaDenegadoError`, `NormaNotFoundError`, `PeriodoSinTasaError`, `CorpusInconsistenteError`, `RateLimitExceededError`) con mapeo documentado a códigos JSON-RPC 2.0 y `validate_iso_date`.
  - `utils/logging_config.py`: `JsonFormatter` y `get_json_logger` en `stderr` registrando solo metadatos operativos (nunca texto completo de consultas).
  - Reemplazo completo de `raise ValueError/TypeError` en `temporal/`, `rules/`, `agents/` e `integrations/`.
  - `tests/test_exceptions_logging.py`.
- **Métricas antes / después:**
  - `raise ValueError/TypeError` genéricos en rutas críticas (`temporal/`, `rules/`, `agents/`, `integrations/`): 24 -> **0**.
- **Riesgo residual y seguimiento:** Los módulos auxiliares en `knowledge/` mantienen validaciones internas propias; se sugiere unificarlos en una iteración futura si se exponen directamente fuera del servidor MCP.

---

### Tarea 5 — Cerrar la brecha de verificación: tests y CI con cobertura
- **Problema original:** No se medía cobertura en CI ni existía umbral mínimo automatizado sobre los módulos críticos (`temporal/`, `rules/`, `integrations/mcp-server/`).
- **Solución implementada:**
  - Auditoría de los 11 archivos de test originales: 0 tests vacíos (`pass`), 0 triviales (`assert True`) y 0 marcados `skip`.
  - `tests/test_mcp_server_coverage.py`: cobertura integral de las 11 herramientas y métodos JSON-RPC.
  - `requirements.txt` y `pyproject.toml`: incorporación de `pytest-cov>=5.0.0`.
  - `Makefile`: target `test` actualizado con `--cov` y `--cov-fail-under=80`.
  - `.github/workflows/validate-corpus.yml`: matriz Python `3.10`, `3.11`, `3.12`, umbral `--cov-fail-under=80` y subida de artefacto `coverage.xml`.
  - `README.md`: badges de cobertura (`84.42%`), matriz Python y CI.
- **Métricas antes / después (cobertura por módulo tras última edición):**
  - `temporal/engine.py`: **86%**
  - `rules/cumplimiento/calculadora_cumplimiento.py`: **93%**
  - `rules/iva/calculadora_iva.py`: **93%**
  - `rules/renta/calculadora_renta.py`: **92%**
  - `integrations/mcp-server/server.py`: **83%**
  - **Total suite crítica:** **84.42%** (131 tests pasando, 0 fallos, 0 skips).
- **Riesgo residual y seguimiento:** La ejecución del workflow en GitHub Actions se validará en el próximo `push` remoto; localmente se validó el comando exacto de pytest+cov y `scripts/build_indices.py`.

---

### Tarea 6 — Roadmap de expansión del corpus normativo (sin ingesta)
- **Problema original:** Faltaba planificación priorizada y verificación oficial de disponibilidad machine-readable para cuerpos normativos pendientes y soporte en esquema/monitor para nuevos tipos documentales.
- **Solución implementada:**
  - `docs/ROADMAP-CORPUS.md`: matriz verificada con HTTP 200 contra BCN Ley Chile, SII, TTA y Diario Oficial; aclaración documental sobre DL 3.475 (Timbres) vs DL 3.529 (Administración Financiera) y DL 3.063 / D. 2.385 (Rentas Municipales) vs Ley 17.235 (Impuesto Territorial); marcado `[POR VERIFICAR]` en referencias sin respaldo oficial (`Ord. Tributaria N° 11.478`, `Normas de Ranas`).
  - `schemas/meta.schema.json`: extensión de `tipo.enum` (`decreto`, `reglamento`, `ordenanza`, `oficio`, `jurisprudencia`, `tratado-internacional`).
  - `scripts/monitor-normativa.py`: soporte para respuestas XML de BCN además de HTML.
- **Métricas antes / después:**
  - Todas las URLs oficiales incluidas en el roadmap verificadas con HTTP 200; `scripts/build_indices.py` ejecutado con código de salida `0`.
- **Riesgo residual y seguimiento:** Antes de ingestar documentos con los nuevos tipos (`decreto`, `jurisprudencia`, etc.), deberá ampliarse la lista `tipos_validos` en `scripts/build_indices.py` y actualizar las URLs 404 históricas del SII en `scripts/config.yaml`.
