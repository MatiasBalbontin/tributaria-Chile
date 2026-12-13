# Guía de Contribución (CONTRIBUTING.md)

¡Gracias por tu interés en contribuir a **tributaria-Chile**! Este repositorio tiene como objetivo ofrecer un corpus estructurado, fidedigno y riguroso de la normativa tributaria chilena, optimizado para consulta humana, análisis jurídico e ingesta por modelos de inteligencia artificial.

Para preservar la coherencia y fidelidad jurídica del proyecto, toda contribución debe seguir los estándares técnicos y editoriales detallados a continuación.

---

## 1. Código de Conducta y Principios Fundamentales

1. **Rigor Jurídico:** La base canónica de comparación es siempre el texto publicado en el **Diario Oficial** y sistematizado por la **Biblioteca del Congreso Nacional de Chile (BCN - Ley Chile)** o las instrucciones del **Servicio de Impuestos Internos (SII)**. No se admiten modificaciones o interpretaciones que alteren el texto legal literal sin soporte en una norma modificatoria oficial.
2. **Respeto y Colaboración:** Mantenemos un entorno constructivo, profesional y accesible para desarrolladores de software, ingenieros de datos, contadores auditores y abogados tributaristas.

---

## 2. Convención de Commits (Conventional Commits)

Exigimos el uso del estándar [Conventional Commits v1.0.0](https://www.conventionalcommits.org/es/v1.0.0/). El mensaje de commit debe tener la siguiente estructura:

```text
<tipo>(<alcance>): <descripción corta en imperativo>

[cuerpo explicativo opcional]

[pie de commit opcional con referencias a issues]
```

### Tipos Permitidos:
- **`norm`**: Actualizaciones legislativas, enmiendas a leyes, circulares o derogaciones en `normativa/`.
  - *Ejemplo:* `norm(dl-824): actualizar articulo-31 con modificaciones ley 21.713`
- **`feat`**: Nuevas funcionalidades técnicas en scripts, generadores de índices o esquemas.
  - *Ejemplo:* `feat(scripts): agregar soporte para deteccion automatica de resoluciones exentas`
- **`fix`**: Corrección de bugs técnicos en scripts, validadores de schemas o workflows.
  - *Ejemplo:* `fix(ci): corregir validacion de rutas en schema meta.schema.json`
- **`docs`**: Mejoras exclusivamente en documentación, guías técnicas, README o gobernanza.
  - *Ejemplo:* `docs(governance): agregar politicas de seguridad y guia de contribucion`
- **`schema`**: Modificaciones al esquema JSON Schema en `schemas/`.
  - *Ejemplo:* `schema(meta): incorporar campo obligatorio para organismo emisor`
- **`refactor`**: Refactorización de código en `scripts/` sin alterar su comportamiento externo.
- **`test`**: Incorporación o corrección de pruebas unitarias y validaciones automáticas.
- **`chore`**: Tareas de mantenimiento, dependencias o configuración interna.

---

## 3. Estándar de Estructura y Estilo en Markdown

Todos los documentos bajo `normativa/` deben apegarse a las siguientes normas:

### 3.1. Convención Estricta de Anclas para Artículos (`#articulo-X`)
Para que los índices cruzados (`index/cross-references.json`) y las citas de agentes IA funcionen de manera determinística, cada artículo debe contar con su identificador o ancla HTML explícita o encabezado normalizado:

1. **Formato en minúsculas y sin acentos:** Utilice guiones como separadores (`#articulo-1`, `#articulo-14-a`, `#articulo-31-n-1`).
2. **Encabezados:** Cada artículo principal debe declararse como título de nivel 3 (`###`):
   ```markdown
   ### <a id="articulo-14-a"></a>Artículo 14 A.- Régimen General Semi-Integrado
   ```
   o bien:
   ```markdown
   ### Artículo 14 A {#articulo-14-a}
   ```
3. **Incisos y Números:** Los numerales internos relevantes que requieran cita cruzada deben etiquetarse mediante anclas HTML con la sintaxis:
   `<a id="articulo-X-n-Y"></a>` (por ejemplo, `<a id="articulo-31-n-3"></a>`).

### 3.2. Citas Textuales y Notas Modificatorias
- El texto del artículo debe transcribirse en su tenor literal vigente.
- Las notas que indiquen la ley modificatoria deben incluirse al final del artículo o inciso en formato de bloque de nota (`> [!NOTE]`) o en cursiva referencial:
  ```markdown
  > *Nota: Inciso modificado por el Artículo 1° N° 4 de la Ley N° 21.713, publicada en el Diario Oficial el 24 de octubre de 2024.*
  ```

---

## 4. Metadatos Estructurados (`meta.json`)

Cada directorio normativo bajo `normativa/<tributo>/leyes/<nombre-norma>/` debe contener un archivo `meta.json` estrictamente conforme a `schemas/meta.schema.json`.

Campos requeridos:
- `id`: Identificador kebab-case único (e.g., `dl-824-ley-impuesto-renta`).
- `short_name`: Nombre común estandarizado (e.g., `LIR`).
- `official_title`: Título oficial completo publicado en el Diario Oficial.
- `type`: Tipo de norma (`ley`, `decreto_ley`, `circular`, `resolucion`).
- `organism`: Organismo emisor (`Congreso Nacional`, `Ministerio de Hacienda`, `SII`).
- `publication_date`: Fecha en formato ISO 8601 (`YYYY-MM-DD`).
- `last_amendment_date`: Fecha de la última ley o decreto modificatorio incorporado.
- `bcn_url`: Enlace canónico permanente en BCN Ley Chile.
- `status`: Estado de vigencia (`vigente`, `derogado_parcial`, `derogado`).
- `topics`: Lista estructurada de materias o tags tributarios.

---

## 5. Verificación Local Antes de Enviar un Pull Request

Antes de enviar un Pull Request, ejecute los siguientes pasos en su entorno local:

1. **Clonar el repositorio y configurar entorno:**
   ```bash
   git clone https://github.com/MatiasBalbontin/tributaria-Chile.git
   cd tributaria-Chile
   python -m venv .venv
   source .venv/bin/activate  # En Windows: .venv\Scripts\activate
   pip install -r scripts/requirements.txt  # o dependencias requeridas
   ```

2. **Ejecutar el validador y generador de índices:**
   ```bash
   python scripts/build_indices.py
   ```
   Este comando realiza:
   - Validación de cada `meta.json` contra `schemas/meta.schema.json`.
   - Reconstrucción de `index/por-tributo.json`, `index/cross-references.json` y `index/metadata-completo.json`.
   - Verificación de la integridad criptográfica y actualización de `index/hashes.json`.

3. **Verificar que no haya advertencias o errores:**
   El script debe concluir con código de salida `0` y confirmar que todos los esquemas y anclas están intactos.

---

## 6. Proceso de Pull Request (PR)

1. **Crear una rama con nombre descriptivo:**
   - Para reformas normativas: `norm/actualizar-art-31-ley-21713`
   - Para correcciones técnicas: `fix/schema-topics-validation`
   - Para mejoras en CI: `ci/optimizar-workflow-monitoreo`
2. **Completar la plantilla obligatoria:**
   - Complete todos los campos requeridos en `.github/pull_request_template.md`.
   - Indique la referencia a la ley modificatoria de BCN Ley Chile.
3. **Revisión por Pares (Review):**
   - El equipo mantenedor designado en `CODEOWNERS` revisará la consistencia jurídica y técnica.
   - Si se requieren ajustes, realice los commits correspondientes en su rama.
4. **Merge:**
   - Una vez aprobada por los mantenedores y superadas todas las pruebas automáticas en GitHub Actions (`validate-corpus.yml`), el PR será fusionado con estrategia Squash o Rebase.
