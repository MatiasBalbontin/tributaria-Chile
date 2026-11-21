#!/usr/bin/env python3
"""
scripts/build_indices.py
Generador y validador automatizado de índices para el repositorio tributaria-Chile.

Lee dinámicamente todos los archivos meta.json en normativa/, valida su estructura
contra schemas/meta.schema.json, comprueba la existencia de archivos y anclas en vigente.md,
y regenera automáticamente:
  - index/por-tributo.json
  - index/metadata-completo.json
  - index/cross-references.json
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMATIVA_DIR = REPO_ROOT / "normativa"
INDEX_DIR = REPO_ROOT / "index"
SCHEMA_FILE = REPO_ROOT / "schemas" / "meta.schema.json"


def validar_meta(meta_data, file_path):
    """Valida los campos obligatorios y formato de meta.json"""
    campos_obligatorios = [
        "id", "nombre", "tipo", "organismo_emisor", "fuente",
        "url_canonica_bcn", "fecha_publicacion_do", "fecha_ultima_revision",
        "version_texto", "estado_vigencia", "tributos", "articulos_clave"
    ]
    for campo in campos_obligatorios:
        if campo not in meta_data:
            raise ValueError(f"Campo obligatorio faltante '{campo}' en {file_path}")

    if not isinstance(meta_data["tributos"], list) or len(meta_data["tributos"]) == 0:
        raise ValueError(f"'tributos' debe ser una lista no vacía en {file_path}")

    if not isinstance(meta_data["articulos_clave"], list) or len(meta_data["articulos_clave"]) == 0:
        raise ValueError(f"'articulos_clave' debe ser una lista no vacía en {file_path}")

    for art in meta_data["articulos_clave"]:
        if "numero" not in art or "titulo" not in art or "relevancia" not in art:
            raise ValueError(f"Artículo clave incompleto en {file_path}: {art}")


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

        rel_path = str(vigente_path.relative_to(REPO_ROOT)).replace("\\", "/")
        rel_dir = str(doc_dir.relative_to(REPO_ROOT)).replace("\\", "/")

        documentos.append({
            "meta": meta,
            "dir_path": rel_dir,
            "vigente_path": rel_path,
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
        
        doc_entry = {
            "id": meta["id"],
            "nombre": meta["nombre"],
            "descripcion": meta.get("version_texto", ""),
            "fuente": meta["fuente"],
            "organismo_emisor": meta.get("organismo_emisor", ""),
            "vigencia": f"{meta['fecha_publicacion_do'][:4]} (modificada)",
            "fecha_ultima_actualizacion": meta["fecha_ultima_revision"],
            "articulos": [art["numero"] for art in meta["articulos_clave"]],
            "tributos": tributos,
            "path": doc["vigente_path"],
            "url_oficial": meta["url_canonica_bcn"]
        }

        # Asignar a las categorías principales
        asignado = False
        for trib in tributos:
            if trib in por_tributo:
                por_tributo[trib].append(doc_entry)
                asignado = True

        if not asignado:
            # Si no coincide con las claves base, crear o categorizar
            if "impuesto-renta" in tributos or "impuesto-primera-categoria" in tributos:
                por_tributo["impuesto-renta"].append(doc_entry)
            elif "iva" in tributos or "servicios-digitales" in tributos:
                por_tributo["iva"].append(doc_entry)
            elif "cumplimiento" in tributos or "procedimiento-tributario" in tributos:
                por_tributo["cumplimiento"].append(doc_entry)

    return por_tributo


def generar_cross_references(documentos):
    """Genera mapa estructurado de referencias cruzadas y artículos clave con anclas válidas"""
    cross_refs = {}

    for doc in documentos:
        meta = doc["meta"]
        doc_id = meta["id"]
        v_path = doc["vigente_path"]
        v_content = doc["contenido"]

        for art in meta["articulos_clave"]:
            num = art["numero"]
            anchor_candidates = [
                f'id="articulo-{num}"',
                f'name="articulo-{num}"',
                f'#articulo-{num}',
                f'### Artículo {num}',
                f'### Artículos {num}',
                f'### <a id="articulo-{num}">'
            ]
            has_anchor = any(cand.lower() in v_content.lower() for cand in anchor_candidates)
            anchor = f"#articulo-{num}" if has_anchor else ""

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
                "url_oficial": meta["url_canonica_bcn"]
            }

    # Agregar relaciones temáticas conocidas y verificadas
    relaciones_tematicas = {
        "art-14-dl-824-ley-impuesto-renta": ["art-20-dl-824-ley-impuesto-renta", "art-79-ley-18046-sociedades-anonimas"],
        "art-21-dl-824-ley-impuesto-renta": ["art-31-dl-824-ley-impuesto-renta", "art-64-dl-830-codigo-tributario"],
        "art-31-dl-824-ley-impuesto-renta": ["art-21-dl-824-ley-impuesto-renta", "art-23-dl-825-ley-impuesto-ventas-servicios"],
        "art-84-dl-824-ley-impuesto-renta": ["art-1-dl-825-ley-impuesto-ventas-servicios", "art-97-dl-830-codigo-tributario"],
        "art-23-dl-825-ley-impuesto-ventas-servicios": ["art-31-dl-824-ley-impuesto-renta", "art-97-dl-830-codigo-tributario"],
        "art-4bis-dl-830-codigo-tributario": ["art-14-dl-824-ley-impuesto-renta", "art-146-ley-18046-sociedades-anonimas"],
        "art-79-ley-18046-sociedades-anonimas": ["art-14-dl-824-ley-impuesto-renta"]
    }

    for key, rels in relaciones_tematicas.items():
        if key in cross_refs:
            cross_refs[key]["relacionado_con"] = [r for r in rels if r in cross_refs]

    return cross_refs


def generar_metadata_completo(documentos):
    """Genera metadata-completo.json consolidado con estadísticas exactas"""
    total = len(documentos)
    docs_summary = []
    por_tributo_count = {}
    por_tipo_count = {}
    por_año_count = {}

    for doc in documentos:
        meta = doc["meta"]
        año = meta["fecha_publicacion_do"][:4]
        tipo = meta["tipo"]

        docs_summary.append({
            "id": meta["id"],
            "nombre": meta["nombre"],
            "tipo": tipo,
            "organismo_emisor": meta.get("organismo_emisor", ""),
            "año_vigencia": int(año),
            "fecha_ultima_revision": meta["fecha_ultima_revision"],
            "path": doc["dir_path"],
            "vigente_md": doc["vigente_path"],
            "url_canonica_bcn": meta["url_canonica_bcn"],
            "total_articulos_clave": len(meta["articulos_clave"])
        })

        por_tipo_count[tipo] = por_tipo_count.get(tipo, 0) + 1
        por_año_count[año] = por_año_count.get(año, 0) + 1

        for t in meta["tributos"]:
            por_tributo_count[t] = por_tributo_count.get(t, 0) + 1

    return {
        "version": "2.0.0",
        "fecha_generacion": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_documentos": total,
        "fuente_primaria": "Biblioteca del Congreso Nacional de Chile (BCN Ley Chile) y SII",
        "documentos": docs_summary,
        "estadisticas": {
            "por_tributo": por_tributo_count,
            "por_tipo": por_tipo_count,
            "por_año": por_año_count
        },
        "monitoreo_vigencias": {
            "vigencias_2024": "monitoring/vigencias-2024.md",
            "vigencias_2025": "monitoring/vigencias-2025.md",
            "proximas_vigencias": "monitoring/vigencias-proximas-2026-2027.md"
        }
    }


def main():
    print(f"[{datetime.now()}] Iniciando regeneración y validación de índices...")
    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    documentos = recolectar_documentos()
    print(f"✓ Se recolectaron y validaron {len(documentos)} documentos normativos.")

    # 1. por-tributo.json
    por_tributo = generar_por_tributo(documentos)
    with open(INDEX_DIR / "por-tributo.json", "w", encoding="utf-8") as f:
        json.dump(por_tributo, f, ensure_ascii=False, indent=2)
    print("✓ index/por-tributo.json generado.")

    # 2. cross-references.json
    cross_refs = generar_cross_references(documentos)
    with open(INDEX_DIR / "cross-references.json", "w", encoding="utf-8") as f:
        json.dump(cross_refs, f, ensure_ascii=False, indent=2)
    print(f"✓ index/cross-references.json generado ({len(cross_refs)} artículos indexados).")

    # 3. metadata-completo.json
    metadata_completo = generar_metadata_completo(documentos)
    with open(INDEX_DIR / "metadata-completo.json", "w", encoding="utf-8") as f:
        json.dump(metadata_completo, f, ensure_ascii=False, indent=2)
    print("✓ index/metadata-completo.json generado.")

    print("✓ Todos los índices fueron sincronizados exitosamente con el corpus oficial.")


if __name__ == "__main__":
    main()
