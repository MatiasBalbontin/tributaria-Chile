# Matriz de Cobertura Normativa y Trazabilidad Canónica

**Repositorio:** `tributaria-Chile`  
**Estándar de Metadatos:** Schema v2 (Draft-07)  
**Última Auditoría:** 2026-11-28  
**Fuentes Canónicas Primarias:** Biblioteca del Congreso Nacional (BCN / Ley Chile) y Servicio de Impuestos Internos (SII)  

---

## 1. Alcance General y Propósito

El repositorio `tributaria-Chile` constituye la base de conocimiento estructurada de referencia para la legislación tributaria, societaria y de fiscalización fiscal de Chile. Este documento formaliza el mapa de cobertura normativa, detallando el corpus legal consolidado, los artículos analizados con anclas verificadas, la integración cronológica de reformas estructurales y la hoja de ruta de los módulos en desarrollo.

---

## 2. Matriz de Cuerpos Normativos Vigentes Incorporados

A continuación se resume el estado de consolidación técnica de los cuatro pilares legales del sistema tributario y corporativo chileno:

| Identificador Canónico | Denominación Oficial | Organismo Emisor | Enlace Oficial BCN | Vigencia / Estado | Snapshot Local |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `dl-824-ley-impuesto-renta` | **Decreto Ley N° 824 de 1974**<br>Ley sobre Impuesto a la Renta (LIR) | Ministerio de Hacienda / SII | [Norma 6368](https://www.bcn.cl/leychile/navegar?idNorma=6368) | Vigente (hasta Ley 21.713) | `normativa/impuesto-renta/leyes/dl-824-ley-impuesto-renta/vigente.md` |
| `dl-825-ley-impuesto-ventas-servicios` | **Decreto Ley N° 825 de 1974**<br>Ley sobre Impuesto a las Ventas y Servicios (IVA) | Ministerio de Hacienda / SII | [Norma 6369](https://www.bcn.cl/leychile/navegar?idNorma=6369) | Vigente (hasta Ley 21.713) | `normativa/iva/leyes/dl-825-ley-impuesto-ventas-servicios/vigente.md` |
| `dl-830-codigo-tributario` | **Decreto Ley N° 830 de 1974**<br>Código Tributario | Ministerio de Hacienda / SII | [Norma 6374](https://www.bcn.cl/leychile/navegar?idNorma=6374) | Vigente (hasta Ley 21.713) | `normativa/cumplimiento/leyes/dl-830-codigo-tributario/vigente.md` |
| `ley-18046-sociedades-anonimas` | **Ley N° 18.046 de 1981**<br>Ley sobre Sociedades Anónimas | Ministerio de Hacienda / CMF | [Norma 29460](https://www.bcn.cl/leychile/navegar?idNorma=29460) | Vigente (hasta Ley 21.713) | `normativa/cumplimiento/leyes/ley-18046-sociedades-anonimas/vigente.md` |

---

## 3. Articulado Clave Analizado e Indexado

Cada artículo cuenta con su identificador cross-reference unívoco (`art-{numero}-{id_documento}`), descriptor material, nivel de relevancia y enlace anclado al texto íntegro en `vigente.md`.

### 3.1. Ley sobre Impuesto a la Renta (DL 824)
- **Art. 1:** Aprobación del texto de la Ley de la Renta.
- **Art. 2:** Concepto de renta (flujo de riqueza e incremento patrimonial), devengo y percepción.
- **Art. 3:** Principio de territorialidad y residencia fiscal (renta mundial vs. renta de fuente chilena).
- **Art. 14:** Regímenes de tributación corporativa (Régimen General 14 A semi-integrado y Pro Pyme General 14 D N° 3 / Transparente 14 D N° 8).
- **Art. 17:** Ingresos No Constitutivos de Renta (INR), indemnizaciones, devoluciones de capital y reestructuraciones.
- **Art. 20:** Hecho gravado del Impuesto de Primera Categoría (IDPC) sobre rentas del capital y empresas.
- **Art. 21:** Régimen sancionatorio y gravamen especial del 40% a los Gastos Rechazados (art. 33 N° 1).
- **Art. 31:** Requisitos copulativos generales de deducibilidad del gasto tributario (aptitud y correlación con el giro del negocio) y deducciones especiales (depreciación, remuneraciones, créditos incobrables).
- **Art. 42:** Impuesto Único de Segunda Categoría (rentas del trabajo dependiente) y retenciones por honorarios profesionales.
- **Art. 84:** Obligación, base imponible y tasas de Pagos Provisionales Mensuales (PPM).

### 3.2. Ley sobre Impuesto a las Ventas y Servicios (DL 825)
- **Art. 1:** Ámbito material y territorial de aplicación del IVA.
- **Art. 2:** Definiciones legales básicas (venta, servicio, vendedor, prestador de servicios tras la Ley 21.420).
- **Art. 8:** Hechos gravados especiales (importaciones, retiros de socios, arriendos con instalaciones) y servicios digitales provistos desde el exterior (letra n).
- **Art. 12:** Catálogo de exenciones reales de IVA (salud ambulatoria, transporte de pasajeros, educación, exportaciones).
- **Art. 14:** Tasa impositiva general del 19%.
- **Art. 23:** Requisitos copulativos del Crédito Fiscal IVA y restricciones por operaciones no gravadas o exentas.
- **Art. 27 bis:** Régimen de devolución y recuperación anticipada del remanente de crédito fiscal acumulado por inversión en activo fijo.
- **Art. 35 A:** Régimen simplificado de tributación para plataformas y proveedores digitales no residentes ni domiciliados.

### 3.3. Código Tributario (DL 830)
- **Art. 1:** Ámbito de aplicación del Código para la tributación fiscal interna encomendada al SII.
- **Art. 4 bis:** Norma General Antielusiva (NGA), principio de buena fe tributaria y sustancia económica sobre la forma jurídica.
- **Art. 8:** Definiciones legales fundamentales (contribuyente, representante, residencia, giro, liquidación).
- **Art. 21:** Carga de la prueba tributaria radicada en el contribuyente mediante contabilidad fidedigna.
- **Art. 59:** Plazos de caducidad y términos máximos para fiscalizaciones ordinarias (9 meses) y especiales (12 meses).
- **Art. 63:** Citación del contribuyente como trámite administrativo esencial previo a la liquidación.
- **Art. 64:** Potestad de tasación de bases imponibles ante operaciones notoriamente inferiores al valor de mercado.
- **Art. 97:** Catálogo integral de infracciones, contravenciones administrativas y delitos tributarios (comercio clandestino, facturación falsa, omisión de declaraciones).
- **Art. 115:** Procedimiento General de Reclamaciones ante los Tribunales Tributarios y Aduaneros (TTA, Ley 20.322).

### 3.4. Ley sobre Sociedades Anónimas (Ley 18.046)
- **Art. 1:** Naturaleza jurídica de la sociedad anónima y separación patrimonial.
- **Art. 2:** Clasificación legal de sociedades anónimas (abiertas, cerradas y especiales).
- **Art. 41:** Deberes fiduciarios, cuidado y lealtad de los directores.
- **Art. 44:** Régimen de Operaciones con Partes Relacionadas (OPR) en sociedades anónimas cerradas.
- **Art. 51:** Examen independiente de estados financieros por auditores externos registrados ante la CMF.
- **Art. 79:** Regla imperativa de distribución mínima del 30% de dividendos líquidos anuales en sociedades anónimas abiertas.
- **Art. 146:** Procedimiento estricto del Título XVI para Operaciones con Partes Relacionadas en sociedades anónimas abiertas.

---

## 4. Estado de Incorporación de Reformas Estructurales

| Ley de Reforma | Denominación y Fecha DO | Principales Materias Tributarias Impactadas | Estado de Incorporación en Repositorio |
| :--- | :--- | :--- | :---: |
| **Ley N° 21.210** | Modernización Tributaria<br>*(Publicada: 24/02/2020)* | • Reestructuración del Art. 14 LIR (Régimen General 14 A y Pro Pyme 14 D).<br>• Incorporación del IVA a Servicios Digitales transfronterizos (Arts. 8 letra n y 35 A DL 825).<br>• Creación de la Defensoría del Contribuyente (DEDECON) y catálogo de derechos del contribuyente (Art. 8 bis CT). | **100% Incorporado**<br>Textos vigentes consolidados y referencias cruzadas operativas. |
| **Ley N° 21.420** | Reducción de Exenciones Tributarias para Financiamiento PGU<br>*(Publicada: 04/02/2022)* | • Universalización del IVA a las prestaciones de servicios remuneradas (Art. 2 N° 2 DL 825), con exención para sociedades de profesionales y salud humana.<br>• Creación del impuesto único del 10% a la ganancia de capital en acciones de presencia bursátil (Art. 107 LIR).<br>• Eliminación gradual del Crédito Especial de Empresas Constructoras (CEEC). | **100% Incorporado**<br>Articulado actualizado con directrices de vigencia 2023-2027. |
| **Ley N° 21.713** | Cumplimiento de las Obligaciones Tributarias contra la Evasión y Elusión<br>*(Publicada: 24/10/2024)* | • Nuevo procedimiento de levantamiento de secreto bancario con intervención TTA expedita.<br>• Figura del Denunciante Anónimo Remunerado en delitos tributarios.<br>• Obligación a entidades financieras de reportar transferencias reiteradas (>50 abonos en un mes o >100 semestrales).<br>• Endurecimiento de fiscalización sobre comercio informal y plataformas digitales no domiciliadas.<br>• Reformulación procedimental de la Norma General Antielusiva (NGA). | **100% Incorporado**<br>Reflejado en textos de `vigente.md`, metadatos Schema v2 y calendario de vigencias 2024-2025. |

---

## 5. Módulos y Carpetas en Desarrollo

Para alcanzar una cobertura tributaria exhaustiva a nivel dogmático y jurisprudencial, el repositorio cuenta con módulos modulares en fase de expansión:

```
normativa/
├── jurisprudencia-administrativa/    [EN EXPANSIÓN]
│   ├── oficios-sii/                  Pronunciamientos ordinarios vinculantes por año (2020-2026)
│   └── circulares-sii/               Instrucciones técnicas de aplicación general de reformas
├── jurisprudencia-judicial/          [PLANIFICADO]
│   ├── sentencias-tta/               Jurisprudencia contenciosa de Tribunales Tributarios y Aduaneros
│   └── fallos-cs-ica/                Criterios unificados de Corte Suprema y Cortes de Apelaciones
├── tratados-internacionales/         [EN CONSTRUCCIÓN]
│   ├── cdi-vigentes/                 Convenios de Doble Imposición (España, EE.UU., Argentina, etc.)
│   └── ocde-comentarios/             Estándares de Precios de Transferencia y Reglas GloBE Pilar Dos
├── procedimientos-operativos/        [EN EXPANSIÓN]
│   ├── declaraciones-f22-f29/        Instrucciones de llenado de formularios anuales y mensuales
│   └── fiscalizaciones-auditorias/   Manuales de respuesta a requerimientos y citaciones Art. 63
└── estudios-especializados/          [COMPLEMENTARIO]
    └── doctrina-tributaria/          Análisis dogmático de reorganizaciones, M&A y planificación fiscal
```

---

## 6. Criterios de Priorización Normativa

La priorización de incorporación y mantenimiento de normas en `tributaria-Chile` se rige por un marco de decisión ponderado basado en cuatro criterios objetivos:

1. **Jerarquía Normativa y Efecto Vinculante:**
   - Prioridad 1: Leyes de la República y Decretos Leyes (fuerza obligatoria general).
   - Prioridad 2: Decretos Supremos y Reglamentos ministeriales.
   - Prioridad 3: Circulares e instrucciones normativas generales del SII.
   - Prioridad 4: Oficios de jurisprudencia administrativa y fallos judiciales de unificación.

2. **Impacto Financiero y Recaudatorio:**
   - Foco en los impuestos con mayor porcentaje de recaudación fiscal: IVA (~50%), Impuesto a la Renta de Primera Categoría e Impuesto Global Complementario (~40%).

3. **Litigiosidad y Riesgo Fiscal:**
   - Artículos con alta tasa de controversia en sede administrativa o judicial (Norma General Antielusiva Art. 4 bis CT, Gastos Rechazados Art. 21 LIR, Requisitos de Gasto Art. 31 LIR, Cédito Fiscal IVA Art. 23 DL 825, Tasación Art. 64 CT).

4. **Trazabilidad Criptográfica y Temporal:**
   - Toda norma incorporada debe contar con trazabilidad unívoca de fuente oficial (URL canónica BCN Ley Chile), fecha de consulta, hash SHA-256 verificado y monitoreo automatizado de vigencia.
