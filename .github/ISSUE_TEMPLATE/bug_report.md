---
name: "Reporte de Error Técnico (Bug Report)"
about: "Informar sobre un problema en scripts, generación de índices, esquemas JSON o CI"
title: "[BUG]: "
labels: ["bug", "triage"]
assignees: ["MatiasBalbontin"]
---

### 1. Componente Afectado
Seleccione el área técnica donde se presenta la incidencia:
- [ ] Script de generación de índices (`scripts/build_indices.py`)
- [ ] Script de monitoreo normativo (`scripts/monitor-normativa.py`)
- [ ] Esquema JSON de metadatos (`schemas/meta.schema.json`)
- [ ] Workflow de GitHub Actions (`.github/workflows/`)
- [ ] Índice compilado corrupto o desincronizado (`index/*.json`)
- [ ] Enlace o ancla rota (`#articulo-X`) en documentos de `normativa/`
- [ ] Otro:

---

### 2. Comportamiento Observado vs Comportamiento Esperado
- **¿Qué ocurrió?:**  
  *Describa claramente el error o comportamiento inesperado.*
- **¿Qué debió ocurrir?:**  
  *Describa el comportamiento esperado según la especificación del repositorio.*

---

### 3. Pasos para Reproducir
Indique los comandos o acciones exactas para reproducir el fallo:
1. Clonar el repositorio y posicionarse en la raíz.
2. Ejecutar comando: `python scripts/...`
3. Observar la salida o código de retorno.

---

### 4. Logs, Salida de Terminal o Capturas
Si aplica, pegue la traza del error (traceback) o mensaje de error de consola:

```text
[Pegar traza de error aquí]
```

---

### 5. Entorno de Ejecución
- **Sistema Operativo:** (e.g., Linux Ubuntu 22.04, Windows 11, macOS Sequoia)
- **Versión de Python:** (e.g., `python --version` -> Python 3.11.4)
- **Rama o Commit ID:** (e.g., `main`, commit `abc1234`)

---

### 6. Posible Solución (Opcional)
*Si ha identificado la causa raíz o tiene una propuesta de solución técnica, detallarla aquí.*
