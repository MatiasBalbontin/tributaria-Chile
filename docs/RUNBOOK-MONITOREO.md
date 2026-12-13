# Runbook Operacional: Monitoreo Automatizado de Normativa Tributaria

Este runbook detalla los procedimientos operacionales, la arquitectura de detección, el protocolo de gestión de incidentes y el flujo de revisión humana para el sistema de monitoreo continuo del repositorio **tributaria-Chile**.

---

## 1. Arquitectura y Funcionamiento del Monitoreo

### 1.1 Fuentes Oficiales Monitoreadas
El sistema supervisa de manera programada las fuentes normativas de la República de Chile:
1. **Biblioteca del Congreso Nacional (BCN - Ley Chile):**
   - Decreto Ley N° 824 sobre Impuesto a la Renta (`dl_824`).
   - Decreto Ley N° 825 sobre Impuesto a las Ventas y Servicios (`dl_825`).
   - Decreto Ley N° 830 sobre Código Tributario (`dl_830`).
   - Ley N° 18.046 sobre Sociedades Anónimas (`ley_18046`).
2. **Servicio de Impuestos Internos (SII):**
   - Circulares normativas e interpretativas.
   - Resoluciones exentas.

### 1.2 Ciclo Periódico de Ejecución
- **Frecuencia:** Ejecución semanal todos los lunes a las 12:00 UTC (09:00 AM hora de Chile Continental) mediante el workflow de GitHub Actions `.github/workflows/monitor-normativa.yml`.
- **Desencadenador manual:** Soporta ejecución `workflow_dispatch` desde la interfaz web de GitHub para verificaciones fuera de ciclo ante anuncios en el Diario Oficial.

### 1.3 Algoritmo de Detección de Modificaciones
1. **Descarga de Snapshot:** Se realiza una petición HTTP segura simulando un agente institucional con timeout de 20 segundos y reintentos exponenciales.
2. **Preservación Cruda:** El contenido descargado se almacena íntegramente en `_sources/<id-norma>_<timestamp>.html` para auditoría forense y contrastación.
3. **Cálculo Criptográfico:** Se obtiene el hash digest SHA-256 del contenido binario descargado.
4. **Comparación contra Estado Conocido:** Se contrasta con el registro persistente `index/hashes.json`.
5. **Aislamiento de Cambios:** En caso de discrepancia en el hash, el cambio se aísla sin tocar la rama `main`.

---

## 2. Resiliencia, Manejo de Fallos y Rate Limiting

### 2.1 Políticas de Timeout y Reintentos
- **Timeout por solicitud:** 20 segundos (`timeout_segundos` en `scripts/config.yaml`).
- **Reintentos automáticos:** 2 intentos adicionales antes de declarar la fuente no disponible.
- **Degradación Elegante:** Si BCN o SII experimentan caídas de servicio o devuelven códigos HTTP 5xx o 429 (Too Many Requests):
  - El script no detiene la ejecución abruptamente (`fail-safe`).
  - Se registra una advertencia en la consola de GitHub Actions.
  - Se preserva el hash previo en `index/hashes.json`, evitando falsas alertas o pérdidas de trazabilidad.

### 2.2 Mitigación de Bloqueos y Rate Limiting
- **Cabecera User-Agent explícita:** Se identifica como `TributariaChileBot/1.0`.
- **Pausas entre solicitudes:** Si se agregan más de 10 fuentes en el futuro, debe incorporarse un delay de 1.5 a 3 segundos entre llamadas a un mismo host.
- **Acción ante bloqueo persistente (HTTP 403 / CAPTCHA):**
  - Notificar al equipo de infraestructura para rotación de egress IP si se ejecuta en self-hosted runners.
  - Evaluar consulta a través de las APIs públicas de la BCN (OAI-PMH / SPARQL) si el scrape web resulta bloqueado.

---

## 3. Flujo ante una Alerta de Cambio Normativo

### 3.1 Lo que Ocurre Automáticamente (CI/CD)
Cuando el monitor detecta que el hash de una fuente ha variado:
1. **NO se empuja código a `main`:** Queda estrictamente prohibido el commit directo a la rama de producción (`H10 / H5`).
2. **Generación de Rama:** Se crea una rama aislada con la nomenclatura:
   ```bash
   normativa/update-<YYYYMMDD-HHMMSS>
   ```
3. **Generación de Pull Request Estructurado:**
   - La acción `peter-evans/create-pull-request` genera un PR con la etiqueta `normativa-cambio` y `necesita-revision`.
   - El cuerpo del PR (`monitoring/pr_body.md`) describe la norma afectada, los enlaces oficiales, los hashes anterior y nuevo, y la ruta del snapshot.
   - Se asigna automáticamente la revisión a los `CODEOWNERS` (@MatiasBalbontin).
4. **Notificaciones Externas:** Si están configurados `MONITOR_WEBHOOK_URL` o `MONITOR_EMAIL_TO`, se despacha un payload JSON con el resumen de la alerta.

---

## 4. Procedimiento de Revisión Humana por el Especialista Tributario

Todo Pull Request generado automáticamente requiere la intervención obligatoria de un **Especialista Tributario** o Abogado especialista antes de cualquier merge.

### Paso 1: Inspección del Pull Request
1. Acceder al PR generado en GitHub con la etiqueta `normativa-cambio`.
2. Revisar la tabla de normas afectadas y los enlaces a BCN provistos en la descripción.
3. Clonar o cambiar localmente a la rama del PR:
   ```bash
   git fetch origin
   git checkout normativa/update-<timestamp>
   ```

### Paso 2: Análisis Dogmático y Diferencial
1. Inspeccionar el snapshot descargado en `_sources/` contra el texto legal anterior:
   ```bash
   diff -u _sources/<norma>_antiguo.html _sources/<norma>_nuevo.html
   ```
2. Descartar **falsos positivos:**
   - Variaciones exclusivamente cosméticas en el portal de BCN (ej. banners, fechas de generación de pie de página, cambios de CSS/JS de BCN).
   - En caso de ser falso positivo, documentar en el PR y actualizar únicamente el hash para sincronizar.
3. Identificar **cambios normativos reales:**
   - Localizar los artículos modificados, sustituidos o derogados.
   - Revisar la fecha de publicación en el Diario Oficial y la regla de vigencia (vigencia inmediata, primer día del mes siguiente, año tributario posterior, o normas transitorias).

### Paso 3: Actualización del Corpus Legal
1. **Actualizar el texto refundido:**
   Editar `normativa/<tributo>/leyes/<norma>/vigente.md` reflejando fielmente la modificación legal, manteniendo los anclajes de artículos (`#articulo-XX`).
2. **Actualizar los metadatos JSON (`meta.json`):**
   Editar `normativa/<tributo>/leyes/<norma>/meta.json` cumpliendo rigurosamente con `schemas/meta.schema.json` (Schema v2):
   - `version_normativa`: Fecha de la ley modificatoria (formato `YYYY-MM-DD`).
   - `vigencia_hasta`: Si corresponde a una norma derogada o temporal.
   - `articulos_clave`: Agregar o actualizar el resumen del artículo afectado en la lista de artículos clave.
   - `fuente_oficial_url`: Confirmar la URL canónica.

### Paso 4: Regeneración y Validación Local
Ejecutar el comando de reconstrucción de índices y la suite de pruebas:
```bash
# 1. Regenerar catálogos e índices
python scripts/build_indices.py

# 2. Validar esquemas formales
check-jsonschema --schemafile schemas/meta.schema.json normativa/**/meta.json

# 3. Correr suite de pruebas unitarias
pytest -q

# 4. Verificar auditoría de paquetes
pip-audit
```

### Paso 5: Commit y Push de la Revisión Humana
```bash
git add normativa/ index/ monitoring/
git commit -m "normativa: revisión humana e integración de reforma legal a DL 824 [valida especialista]"
git push origin normativa/update-<timestamp>
```

---

## 5. Criterios de Aprobación y Fusión del PR (Quality Gate)

Para que el PR pueda fusionarse a `main`:
1. ✅ **Workflow de Validación Exitoso:** `validate-corpus.yml` debe pasar en verde en todos sus pasos:
   - Validación formal con `check-jsonschema`.
   - Ejecución exitosa de `pytest -q`.
   - Auditoría sin vulnerabilidades conocidas con `pip-audit`.
   - `git diff index/` completamente limpio (índices sincronizados).
2. ✅ **Aprobación de CODEOWNER:** Al menos una aprobación formal registrada por `@MatiasBalbontin`.
3. ✅ **Prohibición de bypass:** No se permite hacer squash & merge sin revisión bajo ninguna circunstancia.

---

## 6. Resolución de Incidencias Operativas (Troubleshooting)

| Síntoma | Causa Raíz Probable | Acción Correctiva |
|:---|:---|:---|
| **CI falla en `validate-corpus` con error de esquema en `meta.json`** | Un campo obligatorio de Schema v2 falta o tiene formato erróneo (ej. fecha sin formato ISO, falta campo `advertencia` o `tributos`). | Revisar mensaje de error de `check-jsonschema`. Corregir el campo en `meta.json` acorde a `schemas/meta.schema.json`. |
| **CI falla indicando `Los índices JSON no están sincronizados`** | Se modificó un `meta.json` o un artículo y no se ejecutó `scripts/build_indices.py` antes del commit. | Ejecutar `python scripts/build_indices.py`, hacer commit de los cambios en `index/` y subir a la rama. |
| **`monitor-normativa` reporta timeout persistente en BCN** | La infraestructura de BCN Ley Chile presenta lentitud o bloqueo temporal de peticiones. | Verificar accesibilidad de la URL en navegador. Si es intermitente, el script continuará conservando el estado previo sin corromper el índice. |
| **Falsos positivos frecuentes por timestamps en HTML de BCN** | BCN genera fechas dinámicas en el HTML crudo. | Adaptar el extractor en `scripts/monitor-normativa.py` para calcular el hash sobre el contenedor principal (`<div id="cuerpo_norma">` o similar) en lugar del HTML completo. |
| **Alerta de vulnerabilidad en `pip-audit`** | Una dependencia de Python en `pyproject.toml` tiene un CVE reportado. | Ejecutar `pip-audit`, identificar el paquete afectado, actualizar la versión mínima en `pyproject.toml` y verificar compatibilidad. |
