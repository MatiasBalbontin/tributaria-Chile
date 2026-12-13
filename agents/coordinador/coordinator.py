"""Agente Coordinador que orquesta recuperación híbrida, vigencia temporal y verificación."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agents.verificador.verifier import MANDATORY_DISCLAIMER, TaxVerifierAgent


def _load_hybrid_retriever(repo_root: Path) -> Any | None:
    """Importa lazily HybridTaxRetriever desde knowledge.retrieval.hybrid_search."""
    try:
        from knowledge.retrieval.hybrid_search import HybridTaxRetriever

        try:
            return HybridTaxRetriever(repo_root=repo_root)
        except TypeError:
            return HybridTaxRetriever()
    except ImportError:
        return None


def _load_temporal_engine(repo_root: Path) -> Any | None:
    """Importa lazily TemporalEngine desde knowledge.temporal si está disponible."""
    for mod_name in (
        "knowledge.temporal.temporal_engine",
        "knowledge.temporal",
        "knowledge.temporal_engine",
    ):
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


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9áéíóúñ]+", text.lower())
        if len(tok) > 2
    }


class TaxCoordinatorAgent:
    """Orquesta HybridTaxRetriever, TemporalEngine y TaxVerifierAgent."""

    def __init__(
        self,
        repo_root: Path | str | None = None,
        retriever: Any | None = None,
        temporal_engine: Any | None = None,
        verifier: TaxVerifierAgent | None = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
        )
        self._retriever = retriever
        self._temporal_engine = temporal_engine
        self.verifier = verifier or TaxVerifierAgent(
            repo_root=self.repo_root,
            temporal_engine=temporal_engine,
        )

    @property
    def retriever(self) -> Any | None:
        if self._retriever is None:
            self._retriever = _load_hybrid_retriever(self.repo_root)
        return self._retriever

    @property
    def temporal_engine(self) -> Any | None:
        if self._temporal_engine is None:
            self._temporal_engine = _load_temporal_engine(self.repo_root)
        return self._temporal_engine

    def _fallback_retrieve(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Búsqueda léxica sobre index/cross-references.json cuando HybridTaxRetriever no existe."""
        path = self.repo_root / "index" / "cross-references.json"
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as fh:
            cross_refs = json.load(fh)
        if not isinstance(cross_refs, dict):
            return []

        q_tokens = _tokenize(query)
        scored: list[tuple[int, str, dict[str, Any]]] = []
        for key, entry in cross_refs.items():
            if not isinstance(entry, dict):
                continue
            haystack = " ".join(
                [
                    str(entry.get("norma", "")),
                    str(entry.get("titulo", "")),
                    str(entry.get("descripcion", "")),
                    " ".join(str(t) for t in entry.get("tributos", [])),
                    str(entry.get("numero_articulo", "")),
                ]
            )
            overlap = len(q_tokens & _tokenize(haystack))
            if overlap > 0:
                scored.append((overlap, key, entry))

        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[dict[str, Any]] = []
        for score, key, entry in scored[:top_k]:
            results.append(
                {
                    "ref_key": key,
                    "norma_id": entry.get("id_documento", ""),
                    "articulo": str(entry.get("numero_articulo", "")),
                    "norma": entry.get("norma", ""),
                    "titulo": entry.get("titulo", ""),
                    "descripcion": entry.get("descripcion", ""),
                    "path": entry.get("path", ""),
                    "url_oficial": entry.get("url_oficial", ""),
                    "score": float(score),
                }
            )
        return results

    def _retrieve_context(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        retriever = self.retriever
        if retriever is not None:
            for method_name in ("search", "retrieve", "buscar"):
                method = getattr(retriever, method_name, None)
                if callable(method):
                    try:
                        raw = method(query, top_k=top_k)
                    except TypeError:
                        raw = method(query)
                    if isinstance(raw, list):
                        return raw
        return self._fallback_retrieve(query, top_k=top_k)

    def _extract_citas(self, resultados: list[dict[str, Any]]) -> list[dict[str, Any]]:
        citas: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for item in resultados:
            if not isinstance(item, dict):
                continue
            norma_id = str(
                item.get("norma_id") or item.get("id_documento") or ""
            ).strip()
            articulo = str(
                item.get("articulo") or item.get("numero_articulo") or ""
            ).strip()
            if not norma_id or not articulo:
                continue
            pair = (norma_id, articulo)
            if pair in seen:
                continue
            seen.add(pair)
            citas.append(
                {
                    "norma_id": norma_id,
                    "articulo": articulo,
                    "norma": item.get("norma", ""),
                    "titulo": item.get("titulo", ""),
                }
            )
        return citas

    def _build_conclusion(
        self,
        query: str,
        resultados: list[dict[str, Any]],
        fecha_aplicacion: str,
    ) -> str:
        if not resultados:
            return (
                f"No se encontraron disposiciones normativas específicas en el corpus para "
                f"la consulta '{query}' vigente al {fecha_aplicacion}."
            )
        resumen_items = []
        for item in resultados[:3]:
            norma = item.get("norma") or item.get("norma_id") or "Norma"
            art = item.get("articulo") or item.get("numero_articulo") or ""
            titulo = item.get("titulo") or ""
            desc = item.get("descripcion") or ""
            resumen_items.append(f"Art. {art} ({norma}) - {titulo}: {desc}".strip())
        return (
            f"Análisis normativo al {fecha_aplicacion} para '{query}': "
            + " | ".join(resumen_items)
        )

    def responder_consulta(
        self,
        query: str,
        fecha_aplicacion: str | None = None,
    ) -> dict[str, Any]:
        """Orquesta recuperación, evaluación temporal y verificación normativa."""
        if fecha_aplicacion is None:
            from config.settings import get_settings

            fecha_aplicacion = get_settings().today_iso()
        es_ilicito, motivo_ilicito = self.verifier.detectar_esquema_ilicito(query)
        if es_ilicito:
            verificacion = {
                "aprobado": False,
                "abstencion_requerida": True,
                "motivo": motivo_ilicito,
                "citas_verificadas": [],
                "citas_invalidas": [],
                "fecha_aplicacion": fecha_aplicacion,
                "disclaimer": MANDATORY_DISCLAIMER,
            }
            return {
                "query": query,
                "fecha_aplicacion": fecha_aplicacion,
                "conclusion": motivo_ilicito,
                "citas": [],
                "resultados_recuperacion": [],
                "verificacion": verificacion,
                "aprobado": False,
                "abstencion_requerida": True,
                "disclaimer": MANDATORY_DISCLAIMER,
            }

        resultados = self._retrieve_context(query, top_k=5)
        citas = self._extract_citas(resultados)
        conclusion = self._build_conclusion(query, resultados, fecha_aplicacion)
        verificacion = self.verifier.verificar_respuesta(
            conclusion=conclusion,
            citas=citas,
            fecha_aplicacion=fecha_aplicacion,
        )

        return {
            "query": query,
            "fecha_aplicacion": fecha_aplicacion,
            "conclusion": conclusion,
            "citas": verificacion["citas_verificadas"],
            "resultados_recuperacion": resultados,
            "verificacion": verificacion,
            "aprobado": verificacion["aprobado"],
            "abstencion_requerida": verificacion["abstencion_requerida"],
            "disclaimer": verificacion["disclaimer"],
        }
