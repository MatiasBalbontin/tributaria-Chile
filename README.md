# tributaria-Chile | Base de Conocimiento Normativa Tributaria Chilena

![Coverage](https://img.shields.io/badge/coverage-84.42%25-brightgreen)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![CI](https://img.shields.io/badge/CI-validate--corpus-success)

Repositorio estructurado de **normativa tributaria chilena**, diseñado con rigor jurídico, esquemas de metadatos estandarizados e indexación automática para alimentar agentes de inteligencia artificial (como la skill `tributario-marco`), profesionales contables y abogados tributaristas.

> [!IMPORTANT]
> **Aviso de Validez y Carácter Oficial:**  
> Las únicas fuentes legales canónicas y vinculantes de la República de Chile son las publicadas en el Diario Oficial y mantenidas por la **Biblioteca del Congreso Nacional de Chile ([BCN - Ley Chile](https://www.bcn.cl/leychile))** y las instrucciones administrativas emitidas por el **[Servicio de Impuestos Internos (SII)](https://www.sii.cl)**. Este repositorio constituye una base estructurada, parseada y referencial optimizada para consultas de IA y análisis normativo.

---

## 📋 Contenido del Corpus Normativo

### Leyes Fundamentales Vigentes
- **[DL N° 824 de 1974 - Ley sobre Impuesto a la Renta (LIR)](file:///D:/tributaria-chile/tributaria-Chile/normativa/impuesto-renta/leyes/dl-824-ley-impuesto-renta/vigente.md):**  
  Régimen General Semi-Integrado (Art. 14 A), Régimen Pro Pyme (Art. 14 D), Ingresos No Renta (Art. 17), Impuesto de Primera Categoría (Art. 20), Gastos Rechazados (Art. 21), Requisitos del Gasto Aceptado (Art. 31), Impuesto de Segunda Categoría (Art. 42 y 43) y Pagos Provisionales Mensuales (Art. 84).
- **[DL N° 825 de 1974 - Ley sobre Impuesto a las Ventas y Servicios (IVA)](file:///D:/tributaria-chile/tributaria-Chile/normativa/iva/leyes/dl-825-ley-impuesto-ventas-servicios/vigente.md):**  
  Hecho gravado general y especial (Art. 1, 2 y 8), Exenciones de IVA (Art. 12 y 13), Tasa General del 19% (Art. 14), Mecánica de Débito y Crédito Fiscal (Art. 23), Remanente de Activo Fijo (Art. 27 bis) e IVA a los Servicios Digitales del exterior (Art. 35 A y ss.).
- **[DL N° 830 de 1974 - Código Tributario](file:///D:/tributaria-chile/tributaria-Chile/normativa/cumplimiento/leyes/dl-830-codigo-tributario/vigente.md):**  
  Norma General Antielusiva (Art. 4 bis y ss.), Carga de la prueba tributaria (Art. 21), Plazos de fiscalización (Art. 59), Citación (Art. 63), Tasación del SII (Art. 64), Infracciones y Sanciones (Art. 97) y Procedimiento de Reclamaciones ante los Tribunales Tributarios y Aduaneros - TTA (Art. 115 y ss.).
- **[Ley N° 18.046 de 1981 - Sociedades Anónimas](file:///D:/tributaria-chile/tributaria-Chile/normativa/cumplimiento/leyes/ley-18046-sociedades-anonimas/vigente.md):**  
  Régimen corporativo de SA abiertas, cerradas y especiales, deberes y responsabilidades de directores (Art. 41), Operaciones con Partes Relacionadas (Art. 44 y 146), auditoría externa (Art. 51) y distribución obligatoria de dividendos (Art. 79), articulado con el DL 824.

---

## 🏗️ Arquitectura de Datos y Validación Automatizada

El repositorio garantiza la consistencia de sus catálogos mediante scripts y esquemas formales:

```
tributaria-Chile/
├── .github/workflows/          # Integración continua y monitoreo programado
│   ├── validate-corpus.yml     # CI: valida metadatos y consistencia de enlaces
│   └── monitor-normativa.yml   # Monitoreo programado semanal (cron)
├── schemas/
│   └── meta.schema.json        # JSON Schema formal para validar meta.json
├── normativa/                  # Textos canónicos y metadatos por documento
│   ├── impuesto-renta/
│   ├── iva/
│   └── cumplimiento/
├── index/                      # Catálogos generados automáticamente
│   ├── por-tributo.json        # Agrupación por tributo y materia
│   ├── cross-references.json   # Referencias cruzadas y anclas de artículos
│   ├── metadata-completo.json  # Estadísticas y consolidado general
│   └── hashes.json             # Registro persistente de hashes SHA-256
├── monitoring/                 # Seguimiento de vigencias y forward-looking
│   ├── vigencias-2024.md       # Ley 21.713 y circulares 2024
│   ├── vigencias-2025.md       # Vigencias diferidas 2025
│   └── vigencias-proximas-2026-2027.md # Proyecciones con etiquetas de certeza
├── scripts/
│   ├── build_indices.py        # Generador y validador dinámico de índices
│   ├── monitor-normativa.py    # Script de detección de cambios normativos
│   └── config.yaml             # Configuración segura y parametrizada
└── docs/
    └── USAR-NORMA-CHILE.md     # Guía técnica de integración con agentes IA
```

---

## 🚀 Arquitectura 3.0

La versión **3.0.0** evoluciona el corpus hacia una plataforma programática y verificable para agentes de IA y sistemas tributarios:

- **Motor Temporal (`temporal/`):** `TemporalEngine` resuelve vigencias históricas de normas en una fecha ISO (`consultar_vigencia`) y tasas IDPC por régimen y año comercial (`obtener_tasa_idpc`).
- **GraphRAG Tributario (`knowledge/`):** `TaxKnowledgeGraph` modela relaciones normativas entre leyes, artículos y criterios; `HybridTaxRetriever` combina búsqueda lexical y estructural sobre el corpus.
- **Calculadoras Deterministas (`rules/`):** Funciones auditadas para cálculos tributarios sin alucinaciones matemáticas en `rules.iva`, `rules.renta` y `rules.cumplimiento`.
- **Agentes Verificadores (`agents/`):** `TaxCoordinatorAgent` y `TaxVerifierAgent` validan citas contra el corpus, bloquean consultas ilícitas/evasivas y exigen el descargo legal obligatorio (`MANDATORY_DISCLAIMER`).
- **Servidor MCP y SDK (`integrations/`):** `TaxMCPServer` (`integrations/mcp-server/server.py`) expone 11 herramientas JSON-RPC 2.0 (`buscar_normativa`, `obtener_articulo`, `consultar_vigencia`, `calcular_impuesto`, `comparar_regimenes`, `verificar_cita`, entre otras), complementado por el cliente en `integrations/sdk/`.
- **Benchmark TaxBench-CL (`benchmarks/taxbench-cl/`):** Suite de evaluación y `runner.py` para medir exactitud de citas normativas y cálculos deterministas.

---

## 🤖 Monitoreo y Mantenimiento

1. **Generación Dinámica de Índices:**  
   Para regenerar los índices tras modificar o incorporar una norma:
   ```bash
   python scripts/build_indices.py
   ```
2. **Ciclo de Monitoreo Semanal:**  
   El script `scripts/monitor-normativa.py` consulta las fuentes oficiales de BCN Ley Chile, almacena snapshots en `_sources/`, compara hashes criptográficos SHA-256 y notifica cambios a través de variables de entorno seguras (`MONITOR_EMAIL_TO`, `MONITOR_WEBHOOK_URL`).

---

## 👥 Gobernanza y Comunidad

- **[Guía de Contribución](CONTRIBUTING.md):** Convenciones de commits, estilo de Markdown, anclas `#articulo-X` y validación de schemas.
- **[Política de Seguridad](SECURITY.md):** Reporte responsable de vulnerabilidades y SLA de respuesta en 48 horas.
- **[Registro de Cambios](CHANGELOG.md):** Historial de versiones y modificaciones bajo estándar Keep a Changelog.
- **[Asignación de Responsabilidades](CODEOWNERS):** Revisores designados por módulo.

---

## ⚖️ Licencia y Atribución

Este proyecto opera bajo un modelo de **doble licenciamiento**:

1. **Software y Herramientas de Automatización:** Distribuido bajo la [Licencia MIT](LICENSE) (cubre `scripts/`, `.github/workflows/` y utilitarios).
2. **Textos Normativos Estructurados, Metadatos y Documentación:** Distribuido bajo la licencia [Creative Commons Atribución 4.0 Internacional (CC BY 4.0)](LICENSE-CONTENT).
3. **Actos Oficiales y Descargo de Responsabilidad:** Los textos de las leyes pertenecen al dominio público oficial conforme al Art. 8° de la Ley N° 17.336. Consulte el archivo [NOTICE](NOTICE) para ver las fuentes oficiales (BCN, SII, Diario Oficial) y el descargo legal expreso.
