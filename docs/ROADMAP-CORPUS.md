# Roadmap de Expansión del Corpus Normativo (`tributaria-Chile`)

**Estado:** Planificación aprobada para preparación de pipeline (**NO ingestado aún**)  
**Fecha de verificación oficial:** 2026-12-13  
**Estándar de Metadatos:** Schema v2 (`schemas/meta.schema.json`)  
**Fuentes Primarias Verificadas:** Biblioteca del Congreso Nacional (`bcn.cl/leychile` y XML `leychile.cl/Consulta/obtxml`), Servicio de Impuestos Internos (`sii.cl` y `www3.sii.cl/normaInternet/`), Tribunales Tributarios y Aduaneros (`tta.cl`) y Diario Oficial (`diariooficial.interior.gob.cl`).

> [!IMPORTANT]
> Este documento contiene exclusivamente datos verificados contra fuentes oficiales en la fecha de consulta. Cualquier referencia normativa ambigua o no localizada en los registros oficiales queda marcada explícitamente como `[POR VERIFICAR]`.

---

## 1. Diagnóstico del Corpus Actual vs. Brechas Identificadas

El corpus vigente cubre los cuatro pilares estructurales (`DL 824` LIR, `DL 825` IVA, `DL 830` Código Tributario, `Ley 18.046` Sociedades Anónimas). Las brechas prioritarias para asesoría tributaria integral en Chile son:

1. **Impuestos Especiales y Documentarios:** Impuesto de Timbres y Estampillas (`DL N° 3.475` de 1980).
2. **Tributación Municipal y Territorial:** Rentas Municipales (`DL N° 3.063` de 1979 y su texto refundido `Decreto N° 2.385` de 1996) e Impuesto Territorial (`Ley N° 17.235`, texto refundido `DFL N° 1` de 1998).
3. **Doctrina Administrativa SII:** Circulares y Resoluciones SII (con corrección de URLs en `scripts/config.yaml`, ya que los índices genéricos `/circulares/` y `/resoluciones/` retornan HTTP 404) y Administrador de Contenido Normativo (`www3.sii.cl/normaInternet/`).
4. **Jurisprudencia Contenciosa Tributaria:** Sentencias definitivas y fallos relevantes de los Tribunales Tributarios y Aduaneros (`tta.cl/jurisprudencia/`).
5. **Referencias Ambiguas / No Verificadas:** `Ord. Tributaria N° 11.478` y `Normas de Ranas` requieren aclaración antes de asignar recursos de ingesta (`[POR VERIFICAR]`).

> **Nota de verificación sobre DL 3.475 vs. DL 3.529 de 1980:**  
> En BCN Ley Chile, el **Impuesto de Timbres y Estampillas** corresponde al **DL N° 3.475 de 1980** (`idNorma=7137`), que sustituyó al DL N° 619 de 1974. Por su parte, el **DL N° 3.529 de 1980** (`idNorma=7162`) corresponde a *"Normas Complementarias de Administración Financiera y de Incidencia Presupuestaria"* (no a Timbres y Estampillas). Ambos quedan documentados con exactitud en la matriz siguiente.

---

## 2. Matriz de Fuentes Oficiales Verificadas (HTTP 200)

| Cuerpo Normativo / Fuente | Identificador BCN / Oficial | URL Oficial Web (HTTP 200) | Endpoint Machine-Readable (HTTP 200) | Estado de Vigencia | Última Modificación / Versión Oficial | Estructura Disponible |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DL N° 3.475 de 1980**<br>Ley sobre Impuesto de Timbres y Estampillas (Ministerio de Hacienda) | `idNorma=7137` | [BCN Ley Chile 7137](https://www.bcn.cl/leychile/navegar?idNorma=7137) | [BCN XML 7137](https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=7137) *(52.4 KB)* | Vigente (`no derogado`) | Promulgación: `1980-08-29`<br>Publicación: `1980-09-04`<br>Última versión BCN: `2026-01-30` | 40 estructuras funcionales: 33 `Artículo` + `Título` |
| **DL N° 3.529 de 1980**<br>Normas Complementarias de Administración Financiera y de Incidencia Presupuestaria (Ministerio de Hacienda) | `idNorma=7162` | [BCN Ley Chile 7162](https://www.bcn.cl/leychile/navegar?idNorma=7162) | [BCN XML 7162](https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=7162) *(43.9 KB)* | Vigente (`no derogado`) | Promulgación: `1980-11-20`<br>Publicación: `1980-12-06`<br>Última versión BCN: `2020-02-24` | 43 estructuras funcionales: 42 `Artículo` + `Artículo Transitorio` |
| **DL N° 3.063 de 1979**<br>Establece Normas sobre Rentas Municipales (Ministerio del Interior — texto histórico base) | `idNorma=7054` | [BCN Ley Chile 7054](https://www.bcn.cl/leychile/navegar?idNorma=7054) | [BCN XML 7054](https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=7054) *(110.3 KB)* | Vigente (`no derogado`; refundido en Decreto 2.385/1996) | Promulgación: `1979-12-24`<br>Publicación: `1979-12-29`<br>Última versión BCN: `1996-11-21` | 93 estructuras funcionales: 78 `Artículo` + `Artículo Transitorio` + `Título` |
| **Decreto N° 2.385 de 1996**<br>Fija Texto Refundido y Sistematizado del DL N° 3.063 de 1979 sobre Rentas Municipales (Ministerio del Interior) | `idNorma=18967` | [BCN Ley Chile 18967](https://www.bcn.cl/leychile/navegar?idNorma=18967) | [BCN XML 18967](https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=18967) *(205.6 KB)* | Vigente (`no derogado`) | Promulgación: `1996-05-30`<br>Publicación: `1996-11-20`<br>Última versión BCN: `2026-10-17` | 107 estructuras funcionales: 94 `Artículo` + `Artículo Transitorio` + `Título` |
| **DFL N° 1 de 1998 (Ley N° 17.235)**<br>Texto Refundido, Coordinado, Sistematizado y Actualizado de la Ley N° 17.235 sobre Impuesto Territorial (Ministerio de Hacienda) | `idNorma=128563` | [BCN Ley Chile 128563](https://www.bcn.cl/leychile/navegar?idNorma=128563) | [BCN XML 128563](https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=128563) *(89.5 KB)* | Vigente (`no derogado`) | Promulgación: `1998-07-01`<br>Publicación: `1998-12-16`<br>Última versión BCN: `2025-03-29` | 45 estructuras funcionales: 34 `Artículo` + `Artículo Transitorio` + `Párrafo` + `Título` |
| **Circulares SII (2024–2026)**<br>Instrucciones normativas de aplicación general | Índices anuales SII | [Circulares 2026](https://www.sii.cl/normativa_legislacion/circulares/2026/indcir2026.htm)<br>[Circulares 2025](https://www.sii.cl/normativa_legislacion/circulares/2025/indcir2025.htm)<br>[Circulares 2024](https://www.sii.cl/normativa_legislacion/circulares/2024/indcir2024.htm) | Índices HTML anuales + PDF individuales | Vigente (publicación continua) | Actualización continua por año calendario (`2024`, `2025`, `2026`) | Listado cronológico HTML por año con enlace a texto/PDF de cada Circular |
| **Resoluciones SII (2024–2026)**<br>Resoluciones exentas y procedimientos | Índices anuales SII | [Resoluciones 2026](https://www.sii.cl/normativa_legislacion/resoluciones/2026/res_ind2026.htm)<br>[Resoluciones 2025](https://www.sii.cl/normativa_legislacion/resoluciones/2025/res_ind2025.htm)<br>[Resoluciones 2024](https://www.sii.cl/normativa_legislacion/resoluciones/2024/res_ind2024.htm) | Índices HTML anuales + PDF individuales | Vigente (publicación continua) | Actualización continua por año calendario (`2024`, `2025`, `2026`) | Listado cronológico HTML por año con enlace a cada Resolución |
| **Administrador de Contenido Normativo (ACN SII)**<br>Jurisprudencia administrativa y oficios | `www3.sii.cl` | [ACN SII](https://www3.sii.cl/normaInternet/) | Portal web dinámico (`normaInternet/`) | Vigente | Actualización continua SII | Buscador y árbol normativo por ley, circular, resolución y oficio |
| **Jurisprudencia TTA**<br>Sentencias definitivas y fallos relevantes | `tta.cl` | [Bases Jurisprudenciales TTA](https://www.tta.cl/jurisprudencia/)<br>[Portal TTA](https://www.tta.cl/) | Portal web HTML (`tta.cl/jurisprudencia/`) | Vigente | Actualización continua TTA | Buscador de sentencias definitivas firmes y fallos relevantes por tribunal/materia |
| **Diario Oficial de la República de Chile** | `diariooficial.interior.gob.cl` | [Diario Oficial](https://www.diariooficial.interior.gob.cl/) | Portal web HTML | Vigente | Publicación diaria oficial | Ediciones electrónicas diarias por fecha y sumario |
| **Ord. Tributaria N° 11.478 / Ordenanza / DFL y reglamento** | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | No localizada en BCN Ley Chile ni en SII bajo "Ord. Tributaria N° 11.478". Posible confusión con Oficio Ordinario SII, Ordenanza de Aduanas (`DFL N° 30/2004`) o norma municipal específica. |
| **Normas de Ranas** | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | `[POR VERIFICAR]` | Sin coincidencia en BCN Ley Chile ni SII (posible error tipográfico de *"Normas de Rentas"* / `DL 3.063` o *"Normas de Renta"*). |

---

## 3. Priorización por Impacto Profesional y Esfuerzo Estimado

| Prioridad | Cuerpo / Fuente | Impacto Profesional | Esfuerzo Estimado | Justificación Técnica |
| :---: | :--- | :---: | :---: | :--- |
| **P1** | **DL N° 3.475 de 1980** (Timbres y Estampillas) | **Muy Alto** | **Bajo–Medio** (33 artículos, 1–2 días) | Gravamen transversal en operaciones de crédito, pagarés, mutuos y reorganizaciones empresariales; texto compacto y bien estructurado en BCN XML. |
| **P1** | **Decreto N° 2.385 de 1996 / DL N° 3.063 de 1979** (Rentas Municipales) | **Muy Alto** | **Medio** (94 artículos, 2–3 días) | Base legal de patentes comerciales/profesionales, capital propio tributario municipal (Art. 24) y sociedades de inversión pasiva. |
| **P1** | **DFL N° 1 de 1998 / Ley N° 17.235** (Impuesto Territorial) | **Alto** | **Bajo–Medio** (34 artículos, 1–2 días) | Contribuciones de bienes raíces, sobretasa Art. 7° bis (Ley 21.210/21.420), exenciones y crédito contra IDPC. |
| **P2** | **Circulares y Resoluciones SII (2024–2026)** | **Muy Alto** | **Medio–Alto** (continuo, 3–5 días base) | Interpretación administrativa vinculante de reformas (`Ley 21.713`, `Ley 21.420`, `Ley 21.210`). Requiere parser HTML/PDF por índice anual. |
| **P2** | **Jurisprudencia TTA (`tta.cl`)** | **Alto** | **Alto** (4–6 días) | Criterios contenciosos sobre NGA, gastos rechazados (Art. 21 LIR), gastos necesarios (Art. 31 LIR) y tasación (Art. 64 CT). |
| **P3** | **DL N° 3.529 de 1980** (Admin. Financiera) | **Bajo–Medio** | **Bajo** (42 artículos, 1 día) | Relevancia acotada a normas presupuestarias/financieras específicas (ej. Fondo de Fomento Art. 38); menor frecuencia en litigio tributario directo. |
| **P4** | **Ítems `[POR VERIFICAR]`** (`Ord. Tributaria N° 11.478`, `Normas de Ranas`) | **N/D** | **Bloqueado** | Requiere aclaración del solicitante / especialista tributario antes de iniciar extracción. |

---

## 4. Fases de Ingesta Planificadas

### Fase 1: Impuestos Especiales, Municipales y Territorial (Corto Plazo)
- **Alcance:** `DL N° 3.475` (`idNorma=7137`), `Decreto N° 2.385` (`idNorma=18967`, texto refundido del `DL N° 3.063`), y `DFL N° 1 de 1998` / `Ley N° 17.235` (`idNorma=128563`).
- **Método:** Descarga canónica desde `leychile.cl/Consulta/obtxml?opt=7&idNorma={id}`, conversión a `vigente.md` con anclas `#articulo-{n}`, cálculo de `hash_sha256` y generación de `meta.json` bajo Schema v2.
- **Prerrequisito técnico:** Sincronizar `tipos_validos` en `scripts/build_indices.py` (línea 50) con los nuevos tipos de `schemas/meta.schema.json` (`decreto`, `reglamento`, `ordenanza`, `oficio`, `jurisprudencia`, `tratado-internacional`) antes de ingestar `Decreto N° 2.385`.

### Fase 2: Doctrina Administrativa SII (Mediano Plazo)
- **Alcance:** Circulares y Resoluciones SII 2024–2026 vinculadas a `DL 824`, `DL 825`, `DL 830` y `DL 3.475`, en `normativa/jurisprudencia-administrativa/circulares-sii/` y `oficios-sii/`.
- **Método:** Monitoreo de índices anuales `indcir{YYYY}.htm` y `res_ind{YYYY}.htm`, descarga selectiva de PDFs/HTMLs relevantes e indexación por `tributos` y `articulos_clave`.
- **Prerrequisito técnico:** Actualizar `scripts/config.yaml` reemplazando las URLs base que retornan 404 (`/circulares/` y `/resoluciones/`) por los índices anuales verificados.

### Fase 3: Jurisprudencia TTA y Normas Complementarias (Mediano–Largo Plazo)
- **Alcance:** Sentencias seleccionadas desde `https://www.tta.cl/jurisprudencia/` en `normativa/jurisprudencia-judicial/sentencias-tta/`, evaluación de `DL N° 3.529` y resolución de ítems `[POR VERIFICAR]`.
- **Método:** Ficha estructurada por sentencia (Rol/RIT, Tribunal, fecha, artículos controvertidos, criterio resuelto) validada contra `meta.schema.json` (`tipo: "jurisprudencia"`).

---

## 5. Preparación Técnica del Pipeline (Estado Actual)

1. **`schemas/meta.schema.json`:** Extendido el `enum` de `tipo` para admitir `"decreto"`, `"reglamento"`, `"ordenanza"`, `"oficio"`, `"jurisprudencia"` y `"tratado-internacional"` junto a los tipos existentes (`decreto-ley`, `ley`, `decreto-con-fuerza-de-ley`, `circular`, `resolucion`, `dictamen`).
2. **`scripts/monitor-normativa.py`:** Adaptado para soportar respuestas XML (`obtxml` de BCN Ley Chile) además de HTML, detectando automáticamente el formato (`xml`/`html`), guardando snapshots con la extensión correspondiente en `_sources/` y normalizando el texto XML de forma determinista sin alterar los hashes HTML actuales.
3. **Configuración sugerida para `scripts/config.yaml` al iniciar Fase 1 (no aplicada aún para no alterar `index/hashes.json`):**
   ```yaml
   # Reemplazar en SII_Normativa (las rutas raíz /circulares/ y /resoluciones/ retornan HTTP 404):
   SII_Normativa:
     endpoints:
       circulares_2026: "https://www.sii.cl/normativa_legislacion/circulares/2026/indcir2026.htm"
       resoluciones_2026: "https://www.sii.cl/normativa_legislacion/resoluciones/2026/res_ind2026.htm"
       acn_sii: "https://www3.sii.cl/normaInternet/"

   # Nuevas fuentes BCN XML (Fase 1):
   BCN_XML_Expansion:
     enabled: false
     endpoints:
       dl_3475: { url: "https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=7137", formato: "xml" }
       dto_2385_rentas_municipales: { url: "https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=18967", formato: "xml" }
       dfl_1_1998_impuesto_territorial: { url: "https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=128563", formato: "xml" }
       dl_3529: { url: "https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=7162", formato: "xml" }
   ```
