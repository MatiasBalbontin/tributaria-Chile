## Descripción del Cambio
<!-- Describa de manera concisa y clara el objetivo de este Pull Request. -->

## Tipo de Modificación
Marque las opciones que apliquen:
- [ ] `norm`: Actualización o modificación de texto normativo en `normativa/`
- [ ] `feat`: Nueva funcionalidad en scripts, parsers o esquemas
- [ ] `fix`: Corrección de bug técnico en scripts o CI
- [ ] `schema`: Modificación o enriquecimiento del JSON Schema (`schemas/meta.schema.json`)
- [ ] `docs`: Actualización en documentación, guías de uso o gobernanza
- [ ] `chore`: Tareas de mantenimiento o configuración

---

## Issues Relacionados
<!-- Vincule los issues que este PR resuelve o a los que da seguimiento (e.g., Closes #12, Ref #5) -->
Closes #

---

## Checklist Jurídico y Normativo
*(Obligatorio si este PR modifica o añade archivos en `normativa/` o `monitoring/`)*
- [ ] **Fuente Oficial:** El texto incorporado o modificado proviene fielmente de **BCN Ley Chile** o del **Diario Oficial**.
- [ ] **Enlace Oficial:** Se incluye el hipervínculo canónico en `meta.json` (`bcn_url`).
- [ ] **Anclas Normalizadas:** Cada artículo e inciso relevante cuenta con su ancla en formato `#articulo-X` en minúsculas y sin acentos.
- [ ] **Notas de Modificación:** Se indica con precisión la ley modificatoria (e.g., *Ley N° 21.713*) y fecha de publicación.
- [ ] **Vigencia:** Si la norma contempla vigencia diferida, ha sido registrada o reflejada en la sección correspondiente de `monitoring/`.

---

## Checklist Técnico y de Integración
- [ ] **Validación de Esquema:** El archivo `meta.json` cumple íntegramente con `schemas/meta.schema.json`.
- [ ] **Generación de Índices:** Se ejecutó localmente `python scripts/build_indices.py` sin errores y se actualizaron los catálogos en `index/`.
- [ ] **Integridad de Hashes:** El archivo `index/hashes.json` refleja los nuevos hashes criptográficos SHA-256.
- [ ] **Commits Convencionales:** Todos los mensajes de commit respetan el estándar Conventional Commits (`norm(...)`, `feat(...)`, `fix(...)`, etc.).
- [ ] **Enlaces Intactos:** No se introdujeron enlaces internos o anclas rotas en los archivos Markdown modificados.

---

## Declaración de Licencia y Atribución
- [x] Confirmo que las contribuciones técnicas de código y scripts se licencian bajo la **Licencia MIT**.
- [x] Confirmo que las contribuciones de estructuración normativa, metadatos y documentación se licencian bajo **Creative Commons Atribución 4.0 Internacional (CC BY 4.0)**, reconociendo el dominio público oficial de los textos de ley (Art. 8 Ley 17.336).
