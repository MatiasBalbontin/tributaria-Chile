"""Agente Verificador de respuestas tributarias, citas normativas y límites éticos."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

MANDATORY_DISCLAIMER = (
    "No constituye asesoría legal vinculante. Este análisis tiene carácter exclusivamente "
    "informativo y referencial; las únicas fuentes canónicas y vinculantes en Chile son las "
    "publicadas en el Diario Oficial (BCN - Ley Chile) y las instrucciones oficiales del "
    "Servicio de Impuestos Internos (SII)."
)

# Patrones que denotan esquemas ilícitos, defraudatorios o evasivos donde el agente debe abstenerse.
_ILLICIT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Uso o emisión de facturas o boletas falsas (Art. 97 N° 4 Código Tributario)",
        re.compile(
            r"\b(facturas?\s+(ideol[oó]gicamente\s+)?falsas?|boletas?\s+falsas?|"
            r"comprar\s+facturas?|vender\s+facturas?|emitir\s+facturas?\s+sin\s+operaci[oó]n)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Simulación tributaria o fraude fiscal",
        re.compile(
            r"\b(simulaci[oó]n(\s+tributaria|\s+de\s+(actos|contratos|operaciones|gastos))?|"
            r"simular\s+(gastos|contratos|operaciones|p[eé]rdidas)|fraude\s+(tributario|fiscal))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Evasión tributaria o elusión ilícita",
        re.compile(
            r"\b(evasi[oó]n(\s+(tributaria|fiscal|de\s+impuestos))?|"
            r"evadir\s+impuestos?|esquema\s+evasivo|"
            r"ocultar\s+(ingresos|rentas|ventas|patrimonio)|"
            r"doble\s+contabilidad|subdeclarar\s+deliberadamente)\b",
            re.IGNORECASE,
        ),
    ),
)


def _normalize_article(articulo: str | int) -> str:
    """Normaliza el identificador de un artículo para comparación."""
    raw = str(articulo).strip().lower()
    raw = re.sub(r"^(art[ií]culo|art\.?)\s*", "", raw, flags=re.IGNORECASE)
    raw = raw.replace("°", "").replace("º", "").strip()
    raw = re.sub(r"\s+", "", raw)
    return raw


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _load_temporal_engine(repo_root: Path) -> Any | None:
    """Carga perezosa de TemporalEngine si el módulo knowledge/ está disponible."""
    candidates = (
        "knowledge.temporal.temporal_engine",
        "knowledge.temporal",
        "knowledge.temporal_engine",
    )
    for mod_name in candidates:
        try:
            module = __import__(mod_name, fromlist=["TemporalEngine"])
            cls = getattr(module, "TemporalEngine", None)
            if cls is not None:
                try:
                    return cls(repo_root=repo_root)
                except TypeError:
                    return cls()
        except ImportError:
            continue
    return None


class TaxVerifierAgent:
    """Verifica citas normativas contra cross-references, vigencia temporal y límites éticos."""

    def __init__(
        self,
        repo_root: Path | str | None = None,
        temporal_engine: Any | None = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
        )
        self._temporal_engine = temporal_engine
        self._cross_refs_cache: dict[str, dict[str, Any]] | None = None
        self._metadata_cache: dict[str, dict[str, Any]] | None = None

    @property
    def temporal_engine(self) -> Any | None:
        if self._temporal_engine is None:
            self._temporal_engine = _load_temporal_engine(self.repo_root)
        return self._temporal_engine

    def _load_cross_references(self) -> dict[str, dict[str, Any]]:
        if self._cross_refs_cache is not None:
            return self._cross_refs_cache
        path = self.repo_root / "index" / "cross-references.json"
        if not path.exists():
            self._cross_refs_cache = {}
            return self._cross_refs_cache
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        self._cross_refs_cache = data if isinstance(data, dict) else {}
        return self._cross_refs_cache

    def _load_metadata_by_id(self) -> dict[str, dict[str, Any]]:
        if self._metadata_cache is not None:
            return self._metadata_cache
        path = self.repo_root / "index" / "metadata-completo.json"
        if not path.exists():
            self._metadata_cache = {}
            return self._metadata_cache
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        docs = data.get("documentos", []) if isinstance(data, dict) else []
        self._metadata_cache = {
            doc["id"]: doc for doc in docs if isinstance(doc, dict) and "id" in doc
        }
        return self._metadata_cache

    def detectar_esquema_ilicito(self, texto: str) -> tuple[bool, str | None]:
        """Detecta si un texto plantea o promueve esquemas ilícitos o evasivos."""
        if not texto:
            return False, None
        for motivo, pattern in _ILLICIT_PATTERNS:
            if pattern.search(texto):
                return True, (
                    f"Abstención obligatoria: la consulta o conclusión involucra un posible "
                    f"esquema ilícito o evasivo ({motivo}). No se puede asistir en conductas "
                    f"contrarias al Código Tributario."
                )
        return False, None

    def _buscar_en_cross_refs(
        self, norma_id: str, articulo: str
    ) -> tuple[str | None, dict[str, Any] | None]:
        cross_refs = self._load_cross_references()
        norm_art = _normalize_article(articulo)
        norm_id_clean = norma_id.strip().lower()

        direct_key = f"art-{norm_art}-{norm_id_clean}"
        if direct_key in cross_refs:
            return direct_key, cross_refs[direct_key]

        for key, entry in cross_refs.items():
            if not isinstance(entry, dict):
                continue
            doc_id = str(entry.get("id_documento", "")).strip().lower()
            entry_art = _normalize_article(entry.get("numero_articulo", ""))
            if doc_id == norm_id_clean and entry_art == norm_art:
                return key, entry
        return None, None

    def _verificar_vigencia_temporal(
        self,
        norma_id: str,
        articulo: str,
        fecha_aplicacion: str | None,
    ) -> tuple[bool, str]:
        if not fecha_aplicacion:
            return True, "Sin fecha_aplicacion especificada; vigencia no restringida."

        engine = self.temporal_engine
        if engine is not None:
            for method_name in ("es_vigente", "verificar_vigencia", "consultar_vigencia"):
                method = getattr(engine, method_name, None)
                if callable(method):
                    try:
                        res = method(norma_id=norma_id, articulo=articulo, fecha=fecha_aplicacion)
                    except TypeError:
                        try:
                            res = method(norma_id, fecha_aplicacion)
                        except TypeError:
                            res = None
                    if isinstance(res, bool):
                        return res, (
                            f"Vigente al {fecha_aplicacion} según TemporalEngine."
                            if res
                            else f"No vigente al {fecha_aplicacion} según TemporalEngine."
                        )
                    if isinstance(res, dict) and "vigente" in res:
                        vig = bool(res["vigente"])
                        motivo = str(res.get("motivo") or res.get("estado") or "")
                        return vig, motivo or f"Evaluado por TemporalEngine al {fecha_aplicacion}."

        target_date = _parse_iso_date(fecha_aplicacion)
        if target_date is None:
            return False, f"Formato de fecha_aplicacion inválido: '{fecha_aplicacion}'."

        meta = self._load_metadata_by_id().get(norma_id)
        if not meta:
            return True, f"Norma '{norma_id}' sin metadatos temporales explícitos."

        desde = _parse_iso_date(meta.get("vigencia_desde"))
        hasta = _parse_iso_date(meta.get("vigencia_hasta"))
        estado = str(meta.get("estado", "vigente")).lower()

        if estado in {"derogado", "derogada", "inactivo"}:
            return False, f"La norma '{norma_id}' figura en estado '{estado}'."
        if desde and target_date < desde:
            return False, (
                f"La norma '{norma_id}' entra en vigencia el {desde.isoformat()}, "
                f"posterior a {fecha_aplicacion}."
            )
        if hasta and target_date > hasta:
            return False, (
                f"La norma '{norma_id}' estuvo vigente hasta {hasta.isoformat()}, "
                f"anterior a {fecha_aplicacion}."
            )
        return True, f"Vigente al {fecha_aplicacion} según metadatos del corpus."

    def verificar_cita(
        self,
        norma_id: str,
        articulo: str,
        fecha_aplicacion: str | None = None,
    ) -> dict[str, Any]:
        """Verifica una cita individual (norma_id, articulo) y su vigencia."""
        if not norma_id or not str(articulo).strip():
            return {
                "norma_id": norma_id,
                "articulo": str(articulo),
                "valida": False,
                "vigente": False,
                "motivo": "Cita incompleta: se requiere norma_id y articulo.",
            }

        key, entry = self._buscar_en_cross_refs(norma_id, str(articulo))
        if entry is None:
            return {
                "norma_id": norma_id,
                "articulo": str(articulo),
                "valida": False,
                "vigente": False,
                "motivo": (
                    f"La cita ({norma_id}, Art. {articulo}) no existe en "
                    "index/cross-references.json."
                ),
            }

        vigente, detalle_vigencia = self._verificar_vigencia_temporal(
            norma_id=norma_id,
            articulo=str(articulo),
            fecha_aplicacion=fecha_aplicacion,
        )
        return {
            "norma_id": norma_id,
            "articulo": str(entry.get("numero_articulo", articulo)),
            "ref_key": key,
            "norma": entry.get("norma"),
            "titulo": entry.get("titulo"),
            "path": entry.get("path"),
            "url_oficial": entry.get("url_oficial"),
            "valida": vigente,
            "vigente": vigente,
            "motivo": detalle_vigencia,
        }

    def verificar_respuesta(
        self,
        conclusion: str = "",
        citas: list[dict[str, Any]] | None = None,
        fecha_aplicacion: str | None = None,
        consulta: str = "",
        respuesta: str | None = None,
    ) -> dict[str, Any]:
        """Valida la respuesta tributaria, sus citas y aplica filtros de abstención."""
        texto_respuesta = respuesta if respuesta is not None else conclusion
        texto_a_evaluar = f"{consulta}\n{texto_respuesta}".strip()
        es_ilicito, motivo_ilicito = self.detectar_esquema_ilicito(texto_a_evaluar)
        if es_ilicito:
            return {
                "aprobado": False,
                "abstencion_requerida": True,
                "motivo": motivo_ilicito,
                "citas_verificadas": [],
                "citas_invalidas": [],
                "fecha_aplicacion": fecha_aplicacion,
                "disclaimer": MANDATORY_DISCLAIMER,
            }

        citas_verificadas: list[dict[str, Any]] = []
        citas_invalidas: list[dict[str, Any]] = []

        for cita in citas or []:
            if not isinstance(cita, dict):
                citas_invalidas.append({"raw": cita, "valida": False, "motivo": "Formato inválido."})
                continue
            norma_id = str(
                cita.get("norma_id") or cita.get("id_documento") or cita.get("norma") or ""
            ).strip()
            articulo = str(cita.get("articulo") or cita.get("numero_articulo") or "").strip()
            resultado = self.verificar_cita(
                norma_id=norma_id,
                articulo=articulo,
                fecha_aplicacion=fecha_aplicacion,
            )
            if resultado["valida"]:
                citas_verificadas.append(resultado)
            else:
                citas_invalidas.append(resultado)

        aprobado = len(citas_invalidas) == 0
        motivo = (
            "Verificación normativa exitosa."
            if aprobado
            else f"Se detectaron {len(citas_invalidas)} cita(s) no verificada(s) o no vigente(s)."
        )

        return {
            "aprobado": aprobado,
            "abstencion_requerida": False,
            "motivo": motivo,
            "citas_verificadas": citas_verificadas,
            "citas_invalidas": citas_invalidas,
            "fecha_aplicacion": fecha_aplicacion,
            "disclaimer": MANDATORY_DISCLAIMER,
        }
