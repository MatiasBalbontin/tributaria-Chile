# Guía de Uso de tributaria-Chile para Skills y Agentes de IA

Esta guía documenta la forma en que agentes inteligentes (como `tributario-marco`) y sistemas automatizados deben interactuar con la base de conocimiento normativa.

---

## 1. Consulta Rápida de Índices Estructurados

### Catálogo por Materia Impositiva (`index/por-tributo.json`)
Agrupa las normas según los tributos principales (`impuesto-renta`, `iva`, `cumplimiento`).

```python
import json
from pathlib import Path

REPO_ROOT = Path(".")

with open(REPO_ROOT / "index" / "por-tributo.json", "r", encoding="utf-8") as f:
    catalogo = json.load(f)

# Listar normas sobre Impuesto a la Renta
for norma in catalogo.get("impuesto-renta", []):
    print(f"Norma: {norma['nombre']}")
    print(f"  Artículos clave: {norma['articulos']}")
    print(f"  Archivo: {norma['path']}")
    print(f"  Enlace oficial BCN: {norma['url_oficial']}\n")
```

---

### Referencias Cruzadas y Artículos (`index/cross-references.json`)
Permite resolver instantáneamente citas normativas con sus anclas `#articulo-X` exactas en `vigente.md`.

```python
with open(REPO_ROOT / "index" / "cross-references.json", "r", encoding="utf-8") as f:
    cross_refs = json.load(f)

# Consultar artículo 31 de la Ley sobre Impuesto a la Renta
art_31 = cross_refs.get("art-31-dl-824-ley-impuesto-renta")
if art_31:
    print(f"Título: {art_31['titulo']}")
    print(f"Ruta al texto: {art_31['path']}")
    print(f"Normas relacionadas: {art_31.get('relacionado_con', [])}")
```

---

## 2. Reglas de Citación para Agentes de IA

Al redactar análisis tributarios, minutas o dictámenes, los agentes deben cumplir las siguientes directrices:

1. **Cita Canónica:** Citar siempre por el número oficial del Decreto Ley o Ley (ej. *"conforme al Artículo 31 del Decreto Ley N° 824 de 1974 (Ley sobre Impuesto a la Renta)"* o *"según el Artículo 23 del Decreto Ley N° 825 de 1974 (Ley sobre Impuesto a las Ventas y Servicios)"*).
2. **Formularios Oficiales:** No citar formularios extranjeros. Las declaraciones anuales corresponden al **Formulario 22 (F22)** y las declaraciones y retenciones mensuales al **Formulario 29 (F29)** o **Formulario 50 (F50)** del Servicio de Impuestos Internos de Chile.
3. **Diferenciación de Vigencias:** En proyecciones o escenarios futuros (2026-2027), indicar de forma explícita si se trata de una norma legal con vigencia diferida (`[PUBLICADO - VIGENCIA DIFERIDA]`) o de un proyecto en trámite (`[EN TRÁMITE LEGISLATIVO]`).
