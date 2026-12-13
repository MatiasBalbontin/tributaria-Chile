# Política de Seguridad (Security Policy)

En el proyecto **tributaria-Chile**, la integridad de los datos normativos, la fiabilidad de los procesos de indexación automatizada y la seguridad de los flujos de integración continua (CI) son esenciales.

---

## 1. Versiones Soportadas

Actualmente se brinda soporte de seguridad activo y corrección de vulnerabilidades a las siguientes ramas y versiones:

| Versión / Rama | Soportada | Estado |
| :--- | :--- | :--- |
| `main` (Corpus 1.x) | :white_check_mark: Sí | Desarrollo activo y producción |
| `< 1.0.0` | :x: No | Obsoleta (migrar a versión actual) |

---

## 2. Alcance de Seguridad

El alcance de seguridad del repositorio comprende:
- **Scripts de Automatización y Parsing (`scripts/`):**  
  Prevención de vulnerabilidades como Command Injection, Path Traversal, deserialización insegura o ejecución arbitraria de código durante la compilación de índices (`build_indices.py`) o ejecución del monitor normativo (`monitor-normativa.py`).
- **Integridad de Esquemas y Metadatos (`schemas/`, `normativa/**/meta.json`):**  
  Resistencia frente a manipulaciones de schemas (ReDoS, Schema Poisoning) y alteración no autorizada de hashes criptográficos SHA-256 (`index/hashes.json`).
- **Flujos de GitHub Actions (`.github/workflows/`):**  
  Protección contra *Script Injection* en workflows, uso indebido de secrets/tokens (`MONITOR_WEBHOOK_URL`, `MONITOR_EMAIL_TO`, `GITHUB_TOKEN`) y políticas de mínimos privilegios en los jobs de CI.
- **Consumo de Dependencias:**  
  Uso de bibliotecas fijadas con dependencias seguras sin vulnerabilidades conocidas (CVEs).

---

## 3. SLA de Respuesta y Compromiso

- **Tiempo de Primera Respuesta (SLA):** Menor a **48 horas**.
- **Evaluación y Triage de Severidad:** Menor a **72 horas**.
- **Mitigación o Parche de Seguridad:** Según la criticidad (vulnerabilidades críticas: objetivo de resolución menor a 7 días hábiles).

---

## 4. Reporte de Vulnerabilidades (Responsible Disclosure)

Solicitamos encarecidamente **NO abrir issues públicos** para reportar fallos de seguridad que puedan poner en riesgo la integridad de los usuarios, secretos de CI o la base de conocimiento.

### Canales para Reportar:
1. **GitHub Security Advisories (Canal Preferente):**  
   En la pestaña de **Security** del repositorio, seleccione **Advisories** y haga clic en **"Report a vulnerability"** (Private Vulnerability Reporting).
2. **Contacto Privado de Seguridad:**  
   Envíe un correo electrónico directamente al mantenedor de seguridad:
   - **Correo:** `seguridad@matiasbalbontin.com` (o contacto en perfil de GitHub `@MatiasBalbontin`)
   - **Asunto sugerido:** `[SECURITY] Reporte de vulnerabilidad en tributaria-Chile - <Componente>`

### Información a Incluir en el Reporte:
- Descripción clara del hallazgo y vector de ataque.
- Componente afectado (`scripts/build_indices.py`, workflow específico, archivo de schema, etc.).
- Pasos detallados para reproducir la vulnerabilidad o Proof of Concept (PoC).
- Impacto potencial estimado (confidencialidad, integridad, disponibilidad).
- Propuesta de mitigación o parche (si dispone de ella).

---

## 5. Divulgación Coordinada

Nos comprometemos a:
- Acusar recibo en un plazo no superior a 48 horas.
- Mantener comunicación fluida y transparente con el reportante durante el proceso de análisis y corrección.
- Acreditar públicamente al investigador o colaborador que reportó la vulnerabilidad (salvo que solicite expresamente anonimato) en el release note y en el `CHANGELOG.md` una vez publicado el parche.

---

## 6. Modelo de Amenazas del Servidor MCP

El servidor MCP (`integrations/mcp-server/server.py`) expone 11 herramientas JSON-RPC 2.0 sobre el corpus normativo y las calculadoras deterministas. A continuación se documentan los vectores de amenaza considerados y sus mitigaciones implementadas:

| Vector de Amenaza | Riesgo | Mitigación Implementada |
| :--- | :--- | :--- |
| **Carga dinámica arbitraria / RCE** | Inyección de nombres de módulos o funciones vía `importlib` / `getattr` | Eliminación de `importlib.import_module` dinámico; reemplazo por registro estático `_ALLOWED_RULE_FUNCTIONS` y whitelist explícita `_ALLOWED_RULE_MODULES`. |
| **Path Traversal y Symlink Escape** | Lectura de archivos sensibles (`../../etc/passwd`, `~/.ssh`, symlinks externos) | Validación estricta en `_resolve_safe_path()` usando `Path.resolve()`, rechazo de `..`, `~`, bytes nulos (`\x00`), verificación de symlinks y restricción a la whitelist de directorios base (`normativa/`, `index/`, `data/`, `monitoring/`, `rules/`). |
| **Inyección / Parámetros Mal Tipados** | Desbordamiento de longitud, tipos `bool` como `int`, `NaN`/`Inf`, fechas inválidas o `norma_id` maliciosos | Sanitización estricta en todas las 11 herramientas (`_sanitize_str`, `_sanitize_int`, `_sanitize_float`, `validate_iso_date`, regex para `norma_id` y `articulo`) rechazando entradas inválidas con código JSON-RPC `-32602`. |
| **Denegación de Servicio (DoS) por Sesión** | Agotamiento de CPU/memoria mediante ráfagas de llamadas | Rate limiting por ventana deslizante por sesión (`_check_rate_limit`) configurable en `OperationalSettings`, devolviendo código `-32029`. |
| **Fuga de Información en Errores / Logs** | Exposición de rutas internas, stack traces o texto de consultas de usuario | Cierre fail-closed (`self.close()`) ante errores de estado no recuperables (`-32000`), respuestas de error controladas y logging JSON estructurado sin contenido de consultas. |

