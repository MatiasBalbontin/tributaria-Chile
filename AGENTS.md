# AGENTS.md — Guía Operacional para Agentes de IA

Este documento define las reglas obligatorias de operación para agentes de inteligencia artificial, LLMs y clientes MCP que consuman el repositorio **tributaria-Chile**.

---

## 1. Principios Inquebrantables

1. **Nunca inventar citas normativas:** Toda referencia a leyes, decretos leyes, artículos, circulares u oficios del SII debe existir y verificarse en `normativa/` o `index/`. Si una norma o artículo no se encuentra en el corpus, el agente debe declararlo explícitamente.
2. **Aritmética estrictamente determinista (`rules/`):** Está prohibido realizar cálculos tributarios de forma aproximada o generativa en texto libre. Todo cálculo de impuestos, tasas, reajustes, intereses o plazos debe ejecutarse mediante las funciones deterministas de `rules/` (`rules.iva`, `rules.renta`, `rules.cumplimiento`).
3. **Resolución temporal obligatoria (`TemporalEngine`):** Antes de aplicar una tasa o regla vigente, verificar la fecha de aplicación o año comercial correspondiente.
4. **Descargo legal obligatorio:** Toda respuesta tributaria o corporativa debe incluir el descargo legal canónico (`MANDATORY_DISCLAIMER` en `agents/verificador/verifier.py`):
   > *"No constituye asesoría legal vinculante. Este análisis tiene carácter exclusivamente informativo y referencial; las únicas fuentes canónicas y vinculantes en Chile son las publicadas en el Diario Oficial (BCN - Ley Chile) y las instrucciones oficiales del Servicio de Impuestos Internos (SII)."*

---

## 2. Cómo Consultar `index/`

Los catálogos en `index/` permiten localizar normas, tributos y referencias cruzadas sin recorrer todo el árbol de archivos:

- `index/por-tributo.json`: Agrupación de normas por tributo y materia (`impuesto-renta`, `iva`, `cumplimiento`).
- `index/cross-references.json`: Mapa de referencias cruzadas entre normas y anclas de artículos (`#articulo-X`).
- `index/metadata-completo.json`: Consolidado de metadatos y estadísticas del corpus.
- `index/hashes.json`: Registro de integridad SHA-256 de los documentos normativos.

---

## 3. Uso de `TemporalEngine` (`temporal/`)

Para resolver vigencias históricas o tasas IDPC por año comercial, instanciar `TemporalEngine` desde `temporal/` (`temporal/engine.py`):

```python
from temporal import TemporalEngine

engine = TemporalEngine()
vigencia = engine.consultar_vigencia(norma_id="dl-824", fecha_aplicacion="2026-12-13")
tasa = engine.obtener_tasa_idpc(regimen="14D3", anio_comercial=2026)
```

- `consultar_vigencia(norma_id, fecha_aplicacion)`: Retorna la versión vigente de la norma en la fecha ISO indicada, incluyendo `norma_modificatoria` y `disposiciones_transitorias`.
- `obtener_tasa_idpc(regimen, anio_comercial)`: Retorna tasa, base legal y condiciones transitorias para regímenes (`14A`, `14D3`, `14D8`, `IVA`, `IA`, `PPM`).

---

## 4. Invocación de `TaxMCPServer`

El servidor MCP JSON-RPC 2.0 en `integrations/mcp-server/server.py` expone 11 herramientas estandarizadas:

- `buscar_normativa`, `obtener_articulo`, `consultar_vigencia`
- `buscar_oficios_sii`, `buscar_jurisprudencia`
- `calcular_impuesto`, `comparar_regimenes`, `analizar_cumplimiento`
- `verificar_cita`, `obtener_calendario`, `detectar_cambios`

Uso programático directo en Python (agregando `integrations/mcp-server` al `sys.path` o vía `importlib`):

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("integrations/mcp-server").resolve()))
from server import TaxMCPServer

mcp = TaxMCPServer()
tools = mcp.list_tools()
```

Al importar desde la ruta de archivo `integrations/mcp-server/server.py`, `TaxMCPServer` inicializa automáticamente `TaxCoordinatorAgent` y `TaxVerifierAgent` para garantizar recuperación híbrida (`knowledge/`), cálculo determinista (`rules/`) y verificación de citas.

---

## 5. Flujo Recomendado para el Agente

1. **Recuperar** contexto normativo mediante `index/` o `HybridTaxRetriever` (`knowledge/retrieval/hybrid_search.py`).
2. **Validar vigencia** en la fecha relevante usando `TemporalEngine`.
3. **Calcular** montos, tasas o plazos invocando `rules/` (nunca mentalmente).
4. **Verificar** citas y límites éticos mediante `TaxVerifierAgent` (abstenerse ante esquemas de evasión, simulación o facturas falsas).
5. **Responder** citando el `norma_id` y artículo exacto, adjuntando el descargo legal obligatorio.
6. **Evaluar** regresiones periódicamente mediante `benchmarks/taxbench-cl/runner.py` (`TaxBenchRunner`).
