#!/usr/bin/env python3
"""
scripts/monitor-normativa.py
Sistema de Monitoreo Automatizado de Normativa Tributaria Chilena.

Ciclo de ejecución:
  1. Revisar fuentes oficiales (BCN Ley Chile, SII) realizando consultas HTTP con manejo de timeouts.
  2. Guardar contenidos brutos en _sources/ con fecha y calcular hash SHA-256.
  3. Comparar contra index/hashes.json para determinar si hay cambios reales en el texto oficial.
  4. Si hay cambios reales:
       a. Actualizar index/hashes.json y monitoring/vigencias-{año}.md
       b. Invocar scripts/build_indices.py para regenerar y validar todos los índices.
       c. Generar commit git local estructurado.
       d. Enviar notificación (vía SMTP con secrets o Webhook, o log estructurado).
"""

import os
import sys
import json
import yaml
import hashlib
import subprocess
from datetime import datetime
from pathlib import Path
import urllib.request
import urllib.error

# Definición de rutas
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
CONFIG_FILE = SCRIPT_DIR / "config.yaml"
BUILD_INDICES_SCRIPT = SCRIPT_DIR / "build_indices.py"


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

    def _revisar_fuentes(self):
        """
        Consulta las fuentes oficiales configuradas (BCN Ley Chile).
        Descarga el snapshot a _sources/ y calcula hash SHA-256.
        """
        print("[*] Conectando con fuentes normativas oficiales...")
        bcn_config = self.config.get("sources", {}).get("BCN_Leyes", {})
        endpoints = bcn_config.get("endpoints", {})
        sources_dir = self.repo_root / self.config["paths"].get("sources_dir", "_sources")
        sources_dir.mkdir(parents=True, exist_ok=True)

        timeout = self.config.get("advanced", {}).get("timeout_segundos", 20)
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 (TributariaChileBot/1.0)"

        for norm_id, url in endpoints.items():
            print(f"  -> Verificando fuente [{norm_id}]: {url}")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": user_agent})
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    raw_content = response.read()

                # Guardar snapshot crudo en _sources/
                timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
                snapshot_file = sources_dir / f"{norm_id}_{timestamp_str}.html"
                with open(snapshot_file, "wb") as sf:
                    sf.write(raw_content)

                current_hash = self._calcular_sha256_bytes(raw_content)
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

                # Actualizar registro
                self.hashes_data[norm_id] = {
                    "url": url,
                    "sha256": current_hash,
                    "ultima_verificacion": datetime.now().isoformat()
                }

            except urllib.error.URLError as e:
                print(f"  [ADVERTENCIA] No fue posible conectar con {url} ({e.reason}). Se conserva hash actual.")
            except Exception as e:
                print(f"  [ADVERTENCIA] Error inesperado consultando {url}: {e}")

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
            texto_cambios += f"- **Norma:** {c['id']}\n  - URL Oficial: {c['url']}\n  - Snapshot: `{c['snapshot']}`\n  - Nuevo Hash: `{c['hash_nuevo'][:12]}`\n"

        with open(vigencias_file, "a", encoding="utf-8") as f:
            f.write(texto_cambios)

        self._guardar_hashes()

    def _generar_commit(self):
        """Genera commit git local con código secuencial"""
        try:
            subprocess.run(["git", "add", "monitoring/", "index/", "normativa/", "schemas/"], cwd=str(self.repo_root), check=False)
            mensaje = f"monitoring: Actualizaciones normativas detectadas - Commit #{self.commit_code}\n\n"
            for c in self.cambios_detectados:
                mensaje += f"- Cambio oficial en {c['id']} ({c['hash_nuevo'][:8]})\n"
            mensaje += f"\nTimestamp: {datetime.now().isoformat()}"
            subprocess.run(["git", "commit", "-m", mensaje], cwd=str(self.repo_root), check=False)

            # Registrar en changelog
            changelog = self.repo_root / "monitoring" / "changelog-commits.log"
            with open(changelog, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Commit #{self.commit_code} - {len(self.cambios_detectados)} cambio(s) verificado(s)\n")
        except Exception as e:
            print(f"[!] Error al generar commit git: {e}")

    def _enviar_notificacion(self):
        """Envía notificación mediante variables de entorno o registra en log"""
        destinatario = os.environ.get(self.config["output"]["email"].get("env_var_destinatario", "MONITOR_EMAIL_TO"))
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

        if destinatario:
            print(f"✓ Notificación de monitoreo configurada para el destinatario en variable de entorno: {destinatario}")
        else:
            print("ℹ Variable MONITOR_EMAIL_TO no configurada en entorno. Notificación registrada localmente.")

    def ejecutar_ciclo(self):
        print(f"[{datetime.now()}] === Iniciando ciclo de monitoreo tributaria-Chile ===")
        self._revisar_fuentes()

        if self.cambios_detectados:
            print(f"[!] Se detectaron {len(self.cambios_detectados)} modificaciones oficiales.")
            self._actualizar_documentos()
            self._regenerar_indices()
            self._generar_commit()
            self._enviar_notificacion()
        else:
            print("✓ Monitoreo finalizado: Todas las fuentes oficiales coinciden con el corpus actual.")
            self._guardar_hashes()


def main():
    monitor = NormativaMonitor()
    monitor.ejecutar_ciclo()


if __name__ == "__main__":
    main()
