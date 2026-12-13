#!/usr/bin/env python3
"""
scripts/monitor-normativa.py
Sistema de Monitoreo Automatizado de Normativa Tributaria Chilena.

Ciclo de ejecución:
  1. Revisar fuentes oficiales (BCN Ley Chile, SII) realizando consultas HTTP con manejo de timeouts y reintentos.
  2. Guardar snapshots brutos en _sources/ con fecha y calcular hash SHA-256.
  3. Comparar contra index/hashes.json para determinar si hay cambios reales en el texto oficial.
  4. Si hay cambios reales:
       a. Actualizar index/hashes.json y monitoring/vigencias-{año}.md
       b. Invocar scripts/build_indices.py para regenerar y validar todos los índices.
       c. Registrar entrada en monitoring/changelog-commits.log.
       d. Generar archivo de reporte monitoring/pr_body.md para el Pull Request automatizado.
       e. Enviar notificación (vía Webhook o registrar en logs).
       f. NO realizar commit ni push directo a main. La creación de rama y PR queda delegada a GitHub Actions.
"""

import os
import re
import sys
import json
import yaml
import hashlib
import smtplib
import subprocess
from datetime import datetime
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

# Definición de rutas
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
CONFIG_FILE = SCRIPT_DIR / "config.yaml"
BUILD_INDICES_SCRIPT = SCRIPT_DIR / "build_indices.py"
PR_BODY_FILE = REPO_ROOT / "monitoring" / "pr_body.md"


class _HTMLTextExtractor(HTMLParser):
    """Extractor de texto plano desde HTML ignorando script, style y noscript."""

    _IGNORED_TAGS = frozenset({"script", "style", "noscript"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._ignore_depth = 0
        self._chunks = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in self._IGNORED_TAGS:
            self._ignore_depth += 1

    def handle_endtag(self, tag):
        if tag.lower() in self._IGNORED_TAGS and self._ignore_depth > 0:
            self._ignore_depth -= 1

    def handle_data(self, data):
        if self._ignore_depth == 0 and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._chunks)).strip()


class NormativaMonitor:
    def __init__(self):
        self.repo_root = REPO_ROOT
        self.config = self._cargar_config()
        self.cambios_detectados = []
        self.hashes_file = self.repo_root / self.config["paths"].get("hashes_file", "index/hashes.json")
        self.hashes_data = self._cargar_hashes()
        self.commit_code = self._generar_codigo_commit()

    def _cargar_config(self):
        """Carga la configuración desde config.yaml"""
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _cargar_hashes(self):
        """Carga o inicializa el registro persistente de hashes"""
        if self.hashes_file.exists():
            try:
                with open(self.hashes_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[!] Error al leer hashes.json ({e}), reinicializando...")
        return {}

    def _guardar_hashes(self):
        """Persiste los hashes actualizados en disco"""
        with open(self.hashes_file, "w", encoding="utf-8") as f:
            json.dump(self.hashes_data, f, ensure_ascii=False, indent=2)

    def _generar_codigo_commit(self):
        """Genera el código de commit secuencial a partir del log histórico"""
        changelog = self.repo_root / "monitoring" / "changelog-commits.log"
        if changelog.exists():
            with open(changelog, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
                for line in reversed(lines):
                    if "Commit #" in line:
                        try:
                            num_str = line.split("Commit #")[1].split()[0]
                            numero = int(num_str)
                            return str(numero + 1).zfill(3)
                        except Exception:
                            continue
        return "001"

    def _calcular_sha256_bytes(self, content_bytes):
        return hashlib.sha256(content_bytes).hexdigest()

    def _normalizar_texto_html(self, raw_bytes: bytes) -> str:
        """Extrae texto visible desde HTML eliminando scripts, estilos, etiquetas y espacios redundantes."""
        html_text = raw_bytes.decode("utf-8", errors="replace")
        parser = _HTMLTextExtractor()
        parser.feed(html_text)
        parser.close()
        return parser.get_text()

    def _normalizar_texto_xml(self, raw_bytes: bytes) -> str:
        """Extrae texto normalizado desde respuestas XML oficiales (ej. BCN obtxml)."""
        try:
            root = ET.fromstring(raw_bytes)
            chunks = [text.strip() for text in root.itertext() if text and text.strip()]
            return re.sub(r"\s+", " ", " ".join(chunks)).strip()
        except ET.ParseError:
            return self._normalizar_texto_html(raw_bytes)

    def _detectar_formato_respuesta(self, url: str, content_type: str, raw_bytes: bytes, formato_cfg: str = "") -> str:
        """Determina si el snapshot recibido corresponde a XML o HTML."""
        if formato_cfg in ("xml", "html"):
            return formato_cfg
        ct_lower = (content_type or "").lower()
        url_lower = url.lower()
        prefix = raw_bytes[:128].lstrip()
        if "xml" in ct_lower or "obtxml" in url_lower or url_lower.endswith(".xml") or prefix.startswith((b"<?xml", b"<Norma")):
            return "xml"
        return "html"

    def _revisar_fuentes(self):
        """
        Consulta todas las fuentes oficiales habilitadas en config.yaml.
        Descarga el snapshot bruto a _sources/ y calcula hash SHA-256 sobre el texto HTML normalizado.
        Implementa reintentos y timeouts según config.yaml.
        """
        print("[*] Conectando con fuentes normativas oficiales...")
        sources = self.config.get("sources", {})
        sources_dir = self.repo_root / self.config["paths"].get("sources_dir", "_sources")
        sources_dir.mkdir(parents=True, exist_ok=True)

        timeout = self.config.get("advanced", {}).get("timeout_segundos", 20)
        reintentos = self.config.get("advanced", {}).get("reintentos", 2)
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 (TributariaChileBot/1.0)"

        for source_name, source_cfg in sources.items():
            if not source_cfg.get("enabled", False):
                continue
            endpoints = source_cfg.get("endpoints", {})
            if not endpoints:
                continue

            print(f"  [*] Revisando fuente [{source_name}]...")
            for norm_id, endpoint_cfg in endpoints.items():
                if isinstance(endpoint_cfg, dict):
                    url = endpoint_cfg.get("url", "")
                    formato_cfg = str(endpoint_cfg.get("formato", "")).lower()
                else:
                    url = str(endpoint_cfg)
                    formato_cfg = ""

                if not url:
                    continue

                print(f"  -> Verificando fuente [{norm_id}]: {url}")
                raw_content = None
                content_type = ""
                for intento in range(reintentos + 1):
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
                        with urllib.request.urlopen(req, timeout=timeout) as response:
                            content_type = response.headers.get("Content-Type", "")
                            raw_content = response.read()
                        break
                    except (urllib.error.URLError, TimeoutError) as e:
                        reason = getattr(e, "reason", e)
                        print(f"     Intento {intento + 1}/{reintentos + 1} falló para {url} ({reason}).")
                    except Exception as e:
                        print(f"     Intento {intento + 1}/{reintentos + 1} falló inesperadamente: {e}")

                if raw_content is None:
                    print(f"  [ADVERTENCIA] No fue posible conectar con {url} tras {reintentos + 1} intentos. Se conserva hash previo.")
                    continue

                formato = self._detectar_formato_respuesta(url, content_type, raw_content, formato_cfg)

                # Guardar snapshot crudo en _sources/
                timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
                snapshot_file = sources_dir / f"{norm_id}_{timestamp_str}.{formato}"
                with open(snapshot_file, "wb") as sf:
                    sf.write(raw_content)

                if formato == "xml":
                    normalized_text = self._normalizar_texto_xml(raw_content)
                else:
                    normalized_text = self._normalizar_texto_html(raw_content)
                current_hash = self._calcular_sha256_bytes(normalized_text.encode("utf-8"))
                prev_record = self.hashes_data.get(norm_id, {})
                prev_hash = prev_record.get("sha256", "")

                if prev_hash and prev_hash != current_hash:
                    print(f"  [!] CAMBIO DETECTADO en {norm_id}: hash anterior {prev_hash[:8]} -> nuevo {current_hash[:8]}")
                    self.cambios_detectados.append({
                        "id": norm_id,
                        "url": url,
                        "hash_previo": prev_hash,
                        "hash_nuevo": current_hash,
                        "fecha": datetime.now().isoformat(),
                        "snapshot": str(snapshot_file.relative_to(self.repo_root)).replace("\\", "/")
                    })
                else:
                    print(f"  [OK] Sin cambios en {norm_id} (hash {current_hash[:8]}).")

                # Actualizar registro de hash
                self.hashes_data[norm_id] = {
                    "url": url,
                    "sha256": current_hash,
                    "ultima_verificacion": datetime.now().isoformat()
                }

    def _regenerar_indices(self):
        """Ejecuta build_indices.py para mantener los catálogos JSON sincronizados"""
        print("[*] Regenerando índices JSON y validando estructura...")
        subprocess.run([sys.executable, str(BUILD_INDICES_SCRIPT)], check=True)

    def _actualizar_documentos(self):
        """Registra los cambios en el archivo de vigencias del año en curso"""
        year_actual = datetime.now().year
        vigencias_file = self.repo_root / "monitoring" / f"vigencias-{year_actual}.md"
        
        texto_cambios = f"\n### Modificación Detectada - Ciclo #{self.commit_code} ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n"
        for c in self.cambios_detectados:
            texto_cambios += f"- **Norma:** {c['id']}\n  - URL Oficial: {c['url']}\n  - Snapshot: `{c['snapshot']}`\n  - Hash Anterior: `{c['hash_previo'][:12]}`\n  - Hash Nuevo: `{c['hash_nuevo'][:12]}`\n"

        with open(vigencias_file, "a", encoding="utf-8") as f:
            f.write(texto_cambios)

        self._guardar_hashes()

        # Registrar en changelog histórico
        changelog = self.repo_root / "monitoring" / "changelog-commits.log"
        with open(changelog, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Registro #{self.commit_code} - {len(self.cambios_detectados)} cambio(s) detectado(s)\n")

    def _generar_cuerpo_pr(self):
        """Genera el contenido markdown estructurado para el Pull Request de actualización"""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        body = f"""## 🚨 Actualización Normativa Oficial Detectada

El sistema de monitoreo automatizado de **tributaria-Chile** ha detectado diferencias de hash SHA-256 en las fuentes oficiales consultadas.

- **Ciclo de Detección:** `#{self.commit_code}`
- **Fecha y Hora de Ejecución:** `{now_str}`
- **Cantidad de Normas con Variación:** `{len(self.cambios_detectados)}`

---

### 📋 Detalle de Modificaciones Oficiales

| Norma | URL Oficial | Hash Anterior | Hash Nuevo | Snapshot Guardado |
|:---|:---|:---|:---|:---|
"""
        for c in self.cambios_detectados:
            body += f"| `{c['id']}` | [Enlace BCN]({c['url']}) | `{c['hash_previo'][:10]}` | `{c['hash_nuevo'][:10]}` | `{c['snapshot']}` |\n"

        body += f"""
---

### 🛠️ Acciones Automatizadas Completadas
1. Se descargaron y preservaron los snapshots crudos en `_sources/`.
2. Se actualizó el registro de hashes en `index/hashes.json`.
3. Se anexó el evento a `monitoring/vigencias-{datetime.now().year}.md`.
4. Se ejecutó `scripts/build_indices.py` para sincronizar los índices del repositorio.

---

### ⚠️ Protocolo Obligatorio de Revisión Humana (Especialista Tributario)
> **IMPORTANTE: NO MERGEAR DIRECTAMENTE ESTE PULL REQUEST.**
> Todo cambio normativo oficial requiere el análisis dogmático y validación jurídica por parte de un especialista tributario calificado antes de incorporarse a `main`.

#### Lista de Verificación para el Revisor:
- [ ] Inspeccionar los archivos HTML descargados en `_sources/` y contrastar contra el Diario Oficial de Chile.
- [ ] Identificar si la modificación corresponde a una reforma de fondo, modificación de artículos o actualización de formato por parte de BCN.
- [ ] Si hay cambios legales sustantivos, actualizar el texto correspondiente en `normativa/<materia>/leyes/<norma>/vigente.md`.
- [ ] Actualizar el archivo `meta.json` correspondiente asegurando cumplimiento estricto con `schemas/meta.schema.json` (Schema v2):
  - [ ] Campo `estado`: vigencia actual.
  - [ ] Campo `version_normativa`: fecha de la última modificación oficial.
  - [ ] Campo `articulos_clave`: incorporar los artículos modificados o nuevos tributos/reglas.
- [ ] Reejecutar localmente `python scripts/build_indices.py` para asegurar consistencia del índice de referencias cruzadas.
- [ ] Verificar que el workflow de CI (`validate-corpus.yml`) apruebe todas las validaciones (JSON Schema, pytest, pip-audit).
- [ ] Aprobar formalmente este Pull Request según el [Runbook de Monitoreo](docs/RUNBOOK-MONITOREO.md).

*Generado automáticamente por el Bot de Monitoreo de tributaria-Chile.*
"""
        with open(PR_BODY_FILE, "w", encoding="utf-8") as f:
            f.write(body)
        print(f"✓ Archivo de cuerpo de PR generado en: {PR_BODY_FILE.relative_to(self.repo_root)}")

    def _limpiar_cuerpo_pr_stale(self):
        """Elimina archivo de PR body residual si no hubo cambios en este ciclo"""
        if PR_BODY_FILE.exists():
            try:
                PR_BODY_FILE.unlink()
            except Exception:
                pass

    def _enviar_notificacion(self):
        """Envía notificación vía Webhook y/o SMTP según variables de entorno, o registra en log."""
        email_cfg = self.config.get("output", {}).get("email", {})
        destinatario = os.environ.get(email_cfg.get("env_var_destinatario", "MONITOR_EMAIL_TO"))
        smtp_host = os.environ.get(email_cfg.get("env_var_smtp_host", "SMTP_HOST"))
        smtp_port = os.environ.get(email_cfg.get("env_var_smtp_port", "SMTP_PORT"))
        smtp_user = os.environ.get(email_cfg.get("env_var_smtp_user", "SMTP_USER"))
        smtp_pass = os.environ.get(email_cfg.get("env_var_smtp_pass", "SMTP_PASS"))
        webhook_url = os.environ.get(self.config["output"]["webhook"].get("env_var_url", "MONITOR_WEBHOOK_URL"))

        if webhook_url:
            try:
                payload = json.dumps({
                    "commit_code": self.commit_code,
                    "cambios": self.cambios_detectados,
                    "timestamp": datetime.now().isoformat()
                }).encode("utf-8")
                req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    print(f"✓ Notificación webhook enviada con código {resp.status}.")
            except Exception as e:
                print(f"[!] Error enviando webhook: {e}")

        if all([destinatario, smtp_host, smtp_port, smtp_user, smtp_pass]):
            try:
                asunto_template = email_cfg.get(
                    "asunto_template",
                    "NORMA-CHILE: Cambios Normativos Detectados - Commit #{commit_code}",
                )
                asunto = asunto_template.format(commit_code=self.commit_code)
                lineas_cambios = [
                    f"- {c['id']}: {c['url']} (hash {c['hash_previo'][:10]} -> {c['hash_nuevo'][:10]}, snapshot: {c['snapshot']})"
                    for c in self.cambios_detectados
                ]
                cuerpo = (
                    f"Se han detectado {len(self.cambios_detectados)} cambios normativos en el ciclo #{self.commit_code}.\n\n"
                    + "\n".join(lineas_cambios)
                )

                msg = EmailMessage()
                msg["Subject"] = asunto
                msg["From"] = smtp_user
                msg["To"] = destinatario
                msg.set_content(cuerpo)

                port = int(smtp_port)
                if port == 465:
                    with smtplib.SMTP_SSL(smtp_host, port, timeout=15) as server:
                        server.login(smtp_user, smtp_pass)
                        server.send_message(msg)
                else:
                    with smtplib.SMTP(smtp_host, port, timeout=15) as server:
                        server.starttls()
                        server.login(smtp_user, smtp_pass)
                        server.send_message(msg)
                print(f"✓ Notificación SMTP enviada a {destinatario}.")
            except Exception as e:
                print(f"[!] Error enviando correo SMTP: {e}")
        else:
            print("ℹ Variables SMTP (MONITOR_EMAIL_TO, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS) no configuradas completamente. Notificación registrada en log.")

    def ejecutar_ciclo(self):
        print(f"[{datetime.now()}] === Iniciando ciclo de monitoreo tributaria-Chile ===")
        self._revisar_fuentes()

        if self.cambios_detectados:
            print(f"[!] Se detectaron {len(self.cambios_detectados)} modificaciones oficiales.")
            self._actualizar_documentos()
            self._regenerar_indices()
            self._generar_cuerpo_pr()
            self._enviar_notificacion()
        else:
            print("✓ Monitoreo finalizado: Todas las fuentes oficiales coinciden con el corpus actual.")
            self._guardar_hashes()
            self._limpiar_cuerpo_pr_stale()


def main():
    monitor = NormativaMonitor()
    monitor.ejecutar_ciclo()


if __name__ == "__main__":
    main()
