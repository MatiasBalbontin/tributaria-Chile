#!/usr/bin/env python3
"""
scripts/build_indices.py
Generador y validador automatizado de índices para el repositorio tributaria-Chile.

Lee dinámicamente todos los archivos meta.json en normativa/, valida su estructura
contra el estándar Schema v2 (Draft-07), comprueba la existencia de archivos y anclas en vigente.md,
y regenera automáticamente:
  - index/por-tributo.json
  - index/cross-references.json (enriquecido con source_url, snapshot_hash y fecha_consulta)
  - index/metadata-completo.json
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import date, datetime
import jsonschema

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from config.settings import get_settings  # noqa: E402

_SETTINGS = get_settings(repo_root=REPO_ROOT)
NORMATIVA_DIR = _SETTINGS.paths.normativa_dir
INDEX_DIR = _SETTINGS.paths.index_dir
SCHEMA_FILE = _SETTINGS.paths.schemas_dir / "meta.schema.json"
RELACIONES_FILE = INDEX_DIR / "relaciones-tematicas.json"


def validar_meta(meta_data, file_path):
    """Valida los campos obligatorios y formato de meta.json según Schema v2"""
    campos_obligatorios = [
        "id", "nombre", "tipo", "organismo_emisor", "fuente",
        "fuente_oficial_url", "fecha_consulta", "vigencia_desde",
        "vigencia_hasta", "estado", "version_normativa", "hash_sha256",
        "snapshot_path", "advertencia", "tributos", "articulos_clave"
    ]
    for campo in campos_obligatorios:
        if campo not in meta_data:
            raise ValueError(f"Campo obligatorio Schema v2 faltante '{campo}' en {file_path}")

    # 1. id
    if not re.match(r"^[a-z0-9-]+$", str(meta_data["id"])):
        raise ValueError(f"'id' debe ser kebab-case alfanumérico en {file_path}")

    # 2. nombre
    if not isinstance(meta_data["nombre"], str) or len(meta_data["nombre"]) < 5:
        raise ValueError(f"'nombre' debe tener al menos 5 caracteres en {file_path}")

    # 3. tipo
    tipos_validos = ["decreto-ley", "ley", "decreto-con-fuerza-de-ley", "circular", "resolucion", "dictamen"]
    if meta_data["tipo"] not in tipos_validos:
        raise ValueError(f"'tipo' inválido '{meta_data['tipo']}' en {file_path}")

    # 4. organismo_emisor y fuente
    if not meta_data.get("organismo_emisor") or not meta_data.get("fuente"):
        raise ValueError(f"'organismo_emisor' y 'fuente' no pueden estar vacíos en {file_path}")

    # 5. fuente_oficial_url
    url = str(meta_data.get("fuente_oficial_url", ""))
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError(f"'fuente_oficial_url' debe ser una URI HTTP(S) válida en {file_path}")

    # 6. fecha_consulta y vigencia_desde
    date_regex = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
    if not re.match(date_regex, str(meta_data.get("fecha_consulta", ""))):
        raise ValueError(f"'fecha_consulta' debe tener formato YYYY-MM-DD en {file_path}")
    if not re.match(date_regex, str(meta_data.get("vigencia_desde", ""))):
        raise ValueError(f"'vigencia_desde' debe tener formato YYYY-MM-DD en {file_path}")

    # 7. estado y vigencia_hasta
    estados_validos = ["vigente", "modificada", "derogada"]
    if meta_data.get("estado") not in estados_validos:
        raise ValueError(f"'estado' debe ser uno de {estados_validos} en {file_path}")

    vig_hasta = meta_data.get("vigencia_hasta")
    if meta_data.get("estado") == "vigente":
        if vig_hasta is not None and not (isinstance(vig_hasta, str) and re.match(date_regex, vig_hasta)):
            raise ValueError(f"Si 'estado' es 'vigente', 'vigencia_hasta' debe ser null o fecha YYYY-MM-DD en {file_path}")
    elif vig_hasta is not None and not (isinstance(vig_hasta, str) and re.match(date_regex, vig_hasta)):
        raise ValueError(f"'vigencia_hasta' debe ser null o fecha YYYY-MM-DD en {file_path}")

    # 8. version_normativa
    if not isinstance(meta_data.get("version_normativa"), str) or len(meta_data["version_normativa"]) < 3:
        raise ValueError(f"'version_normativa' no válida en {file_path}")

    # 9. hash_sha256
    hash_val = str(meta_data.get("hash_sha256", ""))
    if not re.match(r"^[a-f0-9]{64}$", hash_val):
        raise ValueError(f"'hash_sha256' debe ser un hash hexadecimal SHA-256 de 64 caracteres en {file_path}")

    # 10. snapshot_path
    snap_path = REPO_ROOT / meta_data.get("snapshot_path", "")
    if not snap_path.exists():
        raise ValueError(f"'snapshot_path' apunta a un archivo inexistente ({snap_path}) en {file_path}")

    # 11. advertencia
    if not isinstance(meta_data.get("advertencia"), str) or len(meta_data["advertencia"]) < 10:
        raise ValueError(f"'advertencia' debe contener texto descriptivo suficiente en {file_path}")

    # 12. tributos
    if not isinstance(meta_data["tributos"], list) or len(meta_data["tributos"]) == 0:
        raise ValueError(f"'tributos' debe ser una lista no vacía en {file_path}")

    # 13. articulos_clave
    if not isinstance(meta_data["articulos_clave"], list) or len(meta_data["articulos_clave"]) == 0:
        raise ValueError(f"'articulos_clave' debe ser una lista no vacía en {file_path}")

    relevancias_validas = ["alta", "media", "baja"]
    for art in meta_data["articulos_clave"]:
        if "numero" not in art or "titulo" not in art or "relevancia" not in art:
            raise ValueError(f"Artículo clave incompleto en {file_path}: {art}")
        if art["relevancia"] not in relevancias_validas:
            raise ValueError(f"Relevancia inválida '{art['relevancia']}' en {file_path}")

    # 14. Validación formal obligatoria con jsonschema
    if not SCHEMA_FILE.exists():
        raise FileNotFoundError(f"Archivo de esquema obligatorio no encontrado: {SCHEMA_FILE}")
    with open(SCHEMA_FILE, "r", encoding="utf-8") as sf:
        schema = json.load(sf)
    jsonschema.validate(instance=meta_data, schema=schema)


def recolectar_documentos():
    """Recorre normativa/ y recopila todos los documentos válidos con su meta.json"""
    documentos = []

    for meta_path in sorted(NORMATIVA_DIR.rglob("meta.json")):
        doc_dir = meta_path.parent
        vigente_path = doc_dir / "vigente.md"

        if not vigente_path.exists():
            print(f"ADVERTENCIA: Falta vigente.md en {doc_dir}")
            continue

        with open(meta_path, "r", encoding="utf-8") as f:
            try:
                meta = json.load(f)
            except Exception as e:
                raise ValueError(f"Error al parsear JSON en {meta_path}: {e}")

        validar_meta(meta, meta_path)

        # Leer vigente.md para detectar anclas existentes
        with open(vigente_path, "r", encoding="utf-8") as vf:
            vigente_content = vf.read()

        texto_oficial_path = doc_dir / "texto-oficial.md"
        analisis_path = doc_dir / "analisis.md"

        rel_path = str(vigente_path.relative_to(REPO_ROOT)).replace("\\", "/")
        rel_dir = str(doc_dir.relative_to(REPO_ROOT)).replace("\\", "/")
        rel_texto_oficial = (
            str(texto_oficial_path.relative_to(REPO_ROOT)).replace("\\", "/")
            if texto_oficial_path.exists()
            else None
        )
        rel_analisis = (
            str(analisis_path.relative_to(REPO_ROOT)).replace("\\", "/")
            if analisis_path.exists()
            else None
        )

        documentos.append({
            "meta": meta,
            "dir_path": rel_dir,
            "vigente_path": rel_path,
            "texto_oficial_path": rel_texto_oficial,
            "analisis_path": rel_analisis,
            "contenido": vigente_content,
            "meta_path": str(meta_path.relative_to(REPO_ROOT)).replace("\\", "/")
        })

    return documentos


def generar_por_tributo(documentos):
    """Genera diccionario agrupado por tributo"""
    por_tributo = {
        "impuesto-renta": [],
        "iva": [],
        "cumplimiento": [],
        "deducciones-beneficios": [],
        "impuestos-especificos": [],
        "normativa-laboral": []
    }

    for doc in documentos:
        meta = doc["meta"]
        tributos = meta.get("tributos", [])
        vigencia_año = (meta.get("vigencia_desde") or meta.get("fecha_publicacion_do", ""))[:4]
        estado = meta.get("estado", "vigente")

        doc_entry = {
            "id": meta["id"],
            "nombre": meta["nombre"],
            "descripcion": meta.get("version_normativa", meta.get("version_texto", "")),
            "fuente": meta["fuente"],
            "organismo_emisor": meta.get("organismo_emisor", ""),
            "vigencia": f"{vigencia_año} ({estado})",
            "fecha_ultima_actualizacion": meta.get("fecha_consulta", meta.get("fecha_ultima_revision", "")),
            "articulos": [art["numero"] for art in meta["articulos_clave"]],
            "tributos": tributos,
            "path": doc["vigente_path"],
            "url_oficial": meta.get("fuente_oficial_url", meta.get("url_canonica_bcn", "")),
            "source_url": meta.get("fuente_oficial_url", meta.get("url_canonica_bcn", "")),
            "snapshot_hash": meta.get("hash_sha256", "")
        }

        # Asignar a las categorías principales
        asignado = False
        for trib in tributos:
            if trib in por_tributo:
                por_tributo[trib].append(doc_entry)
                asignado = True

        if not asignado:
            if "impuesto-renta" in tributos or "impuesto-primera-categoria" in tributos:
                por_tributo["impuesto-renta"].append(doc_entry)
            elif "iva" in tributos or "servicios-digitales" in tributos:
                por_tributo["iva"].append(doc_entry)
            elif "cumplimiento" in tributos or "procedimiento-tributario" in tributos:
                por_tributo["cumplimiento"].append(doc_entry)

    return por_tributo


def generar_cross_references(documentos):
    """Genera mapa estructurado de referencias cruzadas y artículos clave con anclas válidas y metadatos de trazabilidad"""
    cross_refs = {}

    for doc in documentos:
        meta = doc["meta"]
        doc_id = meta["id"]
        v_path = doc["vigente_path"]
        v_content = doc["contenido"]
        source_url = meta.get("fuente_oficial_url", meta.get("url_canonica_bcn", ""))
        snapshot_hash = meta.get("hash_sha256", "")
        fecha_consulta = meta.get("fecha_consulta", _SETTINGS.today_iso())

        for art in meta["articulos_clave"]:
            num = art["numero"]
            escaped_num = re.escape(str(num))
            html_anchor_re = rf'<a\s+(?:id|name)=["\']articulo-{escaped_num}["\']'
            md_heading_re = rf'^###\s+.*Art[íi]culos?\s+{escaped_num}\b'
            has_anchor = bool(
                re.search(html_anchor_re, v_content, re.IGNORECASE)
                or re.search(md_heading_re, v_content, re.IGNORECASE | re.MULTILINE)
            )
            if not has_anchor:
                raise ValueError(f"Ancla faltante para artículo {num} en {v_path}")
            anchor = f"#articulo-{num}"

            key = f"art-{num}-{doc_id}"
            cross_refs[key] = {
                "id_documento": doc_id,
                "norma": meta["nombre"],
                "numero_articulo": num,
                "titulo": art["titulo"],
                "relevancia": art["relevancia"],
                "descripcion": art.get("descripcion", ""),
                "tributos": meta["tributos"],
                "path": f"{v_path}{anchor}",
                "url_oficial": source_url,
                "source_url": source_url,
                "snapshot_hash": snapshot_hash,
                "fecha_consulta": fecha_consulta
            }

    # Relaciones temáticas externalizadas en index/relaciones-tematicas.json
    if not RELACIONES_FILE.exists():
        raise FileNotFoundError(f"Archivo de relaciones temáticas no encontrado: {RELACIONES_FILE}")
    with open(RELACIONES_FILE, "r", encoding="utf-8") as rf:
        relaciones_tematicas = json.load(rf)

    for key, rels in relaciones_tematicas.items():
        if key not in cross_refs:
            continue
        relacionados_ids = []
        relaciones_detalladas = []
        for rel in rels:
            if isinstance(rel, dict):
                target = rel.get("relacionado_con")
                if target and target in cross_refs:
                    relacionados_ids.append(target)
                    relaciones_detalladas.append(rel)
            elif isinstance(rel, str) and rel in cross_refs:
                relacionados_ids.append(rel)

        cross_refs[key]["relacionado_con"] = relacionados_ids
        if relaciones_detalladas:
            cross_refs[key]["relaciones_detalladas"] = relaciones_detalladas

    return cross_refs


def generar_metadata_completo(documentos):
    """Genera metadata-completo.json consolidado con estadísticas exactas bajo Schema v2"""
    total = len(documentos)
    docs_summary = []
    por_tributo_count = {}
    por_tipo_count = {}
    por_año_count = {}

    for doc in documentos:
        meta = doc["meta"]
        año = (meta.get("vigencia_desde") or meta.get("fecha_publicacion_do", "1974"))[:4]
        tipo = meta["tipo"]
        source_url = meta.get("fuente_oficial_url", meta.get("url_canonica_bcn", ""))

        docs_summary.append({
            "id": meta["id"],
            "nombre": meta["nombre"],
            "tipo": tipo,
            "organismo_emisor": meta.get("organismo_emisor", ""),
            "año_vigencia": int(año),
            "vigencia_desde": meta.get("vigencia_desde", ""),
            "vigencia_hasta": meta.get("vigencia_hasta", None),
            "estado": meta.get("estado", "vigente"),
            "fecha_consulta": meta.get("fecha_consulta", _SETTINGS.today_iso()),
            "fecha_ultima_revision": meta.get("fecha_ultima_revision", meta.get("fecha_consulta", _SETTINGS.today_iso())),
            "version_normativa": meta.get("version_normativa", meta.get("version_texto", "")),
            "hash_sha256": meta.get("hash_sha256", ""),
            "path": doc["dir_path"],
            "vigente_md": doc["vigente_path"],
            "texto_oficial_md": doc.get("texto_oficial_path"),
            "analisis_md": doc.get("analisis_path"),
            "snapshot_path": meta.get("snapshot_path", doc["vigente_path"]),
            "fuente_oficial_url": source_url,
            "url_canonica_bcn": source_url,
            "advertencia": meta.get("advertencia", ""),
            "total_articulos_clave": len(meta["articulos_clave"])
        })

        por_tipo_count[tipo] = por_tipo_count.get(tipo, 0) + 1
        por_año_count[año] = por_año_count.get(año, 0) + 1

        for t in meta["tributos"]:
            por_tributo_count[t] = por_tributo_count.get(t, 0) + 1

    latest_fecha = (
        max(
            doc["meta"].get("fecha_ultima_revision", doc["meta"]["fecha_consulta"])
            for doc in documentos
        )
        if documentos
        else "1970-01-01"
    )

    return {
        "version": "2.0.0",
        "schema_version": "v2",
        "fecha_generacion": f"{latest_fecha} 00:00:00",
        "total_documentos": total,
        "fuente_primaria": "Biblioteca del Congreso Nacional de Chile (BCN Ley Chile) y SII",
        "documentos": docs_summary,
        "estadisticas": {
            "por_tributo": por_tributo_count,
            "por_tipo": por_tipo_count,
            "por_año": por_año_count
        },
        "monitoreo_vigencias": {
            Path(p).stem.replace("-", "_"): p.relative_to(REPO_ROOT).as_posix()
            for p in sorted(
                (
                    _SETTINGS.paths.monitoring_dir
                    if REPO_ROOT == _SETTINGS.paths.repo_root
                    else REPO_ROOT / "monitoring"
                ).glob("vigencias-*.md")
            )
        }
    }


def main():
    print(f"[{datetime.now()}] Iniciando regeneración y validación de índices (Schema v2)...")
    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    documentos = recolectar_documentos()
    print(f"✓ Se recolectaron y validaron {len(documentos)} documentos normativos según Schema v2.")

    # 1. por-tributo.json
    por_tributo = generar_por_tributo(documentos)
    with open(INDEX_DIR / "por-tributo.json", "w", encoding="utf-8") as f:
        json.dump(por_tributo, f, ensure_ascii=False, indent=2)
    print("✓ index/por-tributo.json generado exitosamente.")

    # 2. cross-references.json
    cross_refs = generar_cross_references(documentos)
    with open(INDEX_DIR / "cross-references.json", "w", encoding="utf-8") as f:
        json.dump(cross_refs, f, ensure_ascii=False, indent=2)
    print(f"✓ index/cross-references.json generado con trazabilidad completa ({len(cross_refs)} artículos indexados).")

    # 3. metadata-completo.json
    metadata_completo = generar_metadata_completo(documentos)
    with open(INDEX_DIR / "metadata-completo.json", "w", encoding="utf-8") as f:
        json.dump(metadata_completo, f, ensure_ascii=False, indent=2)
    print("✓ index/metadata-completo.json generado exitosamente.")

    print("✓ Todos los índices fueron sincronizados y verificados con el corpus oficial.")


if __name__ == "__main__":
    main()
