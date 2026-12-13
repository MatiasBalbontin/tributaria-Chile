# Registro de Cambios (Changelog)

Todos los cambios notables en el proyecto **tributaria-Chile** serán documentados en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/) y este proyecto adhiere a [Semantic Versioning (SemVer)](https://semver.org/spec/v2.0.0.html).

---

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
