"""Motor de recuperación híbrida (BM25 + GraphRAG + filtros) para normativa tributaria."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from knowledge.grafo.tax_graph import TaxKnowledgeGraph, _normalize_article

_STOPWORDS_ES: frozenset[str] = frozenset(
    {
        "a",
        "al",
        "con",
        "de",
        "del",
        "el",
        "en",
        "es",
        "la",
        "las",
        "lo",
        "los",
        "o",
        "para",
        "por",
        "que",
        "se",
        "su",
        "sus",
        "un",
        "una",
        "y",
    }
)

_ANCHOR_RE = re.compile(r'<a\s+id=["\']([^"\']+)["\']\s*>\s*</a>', re.IGNORECASE)


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _tokenize(text: str) -> list[str]:
    clean = _strip_accents(text.lower())
    tokens = re.findall(r"[a-z0-9]+", clean)
    return [tok for tok in tokens if tok not in _STOPWORDS_ES]


def _parse_markdown_sections(md_path: Path) -> dict[str, str]:
    """Extrae secciones indexadas por ancla HTML <a id="..."></a>."""
    if not md_path.exists():
        return {}

    content = md_path.read_text(encoding="utf-8")
    sections: dict[str, list[str]] = {}
    current_anchor: str | None = None

    for line in content.splitlines():
        anchor_match = _ANCHOR_RE.search(line)
        if anchor_match:
            current_anchor = anchor_match.group(1).strip()
            cleaned_heading = _ANCHOR_RE.sub("", line).lstrip("#").strip()
            sections[current_anchor] = [cleaned_heading] if cleaned_heading else []
            continue

        if line.startswith("## ") or line.startswith("### "):
            current_anchor = None
            continue

        if current_anchor is not None:
            sections[current_anchor].append(line)

    return {
        anchor: "\n".join(lines).strip()
        for anchor, lines in sections.items()
    }


class BM25Scorer:
    """Implementación Okapi BM25 en Python puro."""

    def __init__(
        self,
        corpus_tokens: list[list[str]],
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus_tokens)
        self.doc_freqs: list[Counter[str]] = []
        self.doc_lengths: list[int] = []
        df: Counter[str] = Counter()

        for tokens in corpus_tokens:
            counts = Counter(tokens)
            self.doc_freqs.append(counts)
            self.doc_lengths.append(len(tokens))
            for term in counts:
                df[term] += 1

        self.avgdl = (
            sum(self.doc_lengths) / self.corpus_size if self.corpus_size > 0 else 0.0
        )
        self.idf: dict[str, float] = {
            term: math.log((self.corpus_size - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in df.items()
        }

    def score_doc(self, query_tokens: list[str], idx: int) -> float:
        if self.corpus_size == 0 or not query_tokens:
            return 0.0

        doc_len = self.doc_lengths[idx]
        if doc_len == 0 or self.avgdl == 0.0:
            return 0.0

        freqs = self.doc_freqs[idx]
        score = 0.0
        for term in query_tokens:
            tf = freqs.get(term, 0)
            if tf == 0:
                continue
            idf = self.idf.get(term, 0.0)
            denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / self.avgdl))
            score += idf * ((tf * (self.k1 + 1.0)) / denom)
        return score


class HybridTaxRetriever:
    """Recuperador híbrido BM25 + filtros normativos + expansión GraphRAG."""

    def __init__(
        self,
        repo_root: str | Path | None = None,
        graph: TaxKnowledgeGraph | None = None,
        temporal_engine: Any = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve()
            if repo_root is not None
            else Path(__file__).resolve().parent.parent.parent
        )
        self.cross_refs_path = self.repo_root / "index" / "cross-references.json"
        self.metadata_path = self.repo_root / "index" / "metadata-completo.json"
        self.graph = graph if graph is not None else TaxKnowledgeGraph(repo_root=self.repo_root)
        self.temporal_engine = temporal_engine

        self._section_cache: dict[Path, dict[str, str]] = {}
        self._doc_metadata: dict[str, dict[str, Any]] = {}
        self._records: list[dict[str, Any]] = []
        self._record_by_node: dict[str, dict[str, Any]] = {}
        self._bm25: BM25Scorer

        self._load_corpus()

    def _get_sections(self, md_path: Path) -> dict[str, str]:
        if md_path not in self._section_cache:
            self._section_cache[md_path] = _parse_markdown_sections(md_path)
        return self._section_cache[md_path]

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}

    def _load_corpus(self) -> None:
        meta_completo = self._load_json(self.metadata_path)
        for doc in meta_completo.get("documentos", []):
            if isinstance(doc, dict) and doc.get("id"):
                self._doc_metadata[str(doc["id"])] = doc

        cross_refs = self._load_json(self.cross_refs_path)
        corpus_tokens: list[list[str]] = []

        for node_id in sorted(cross_refs):
            entry = cross_refs[node_id]
            if not isinstance(entry, dict):
                continue

            raw_path = str(entry.get("path", ""))
            rel_file, _, anchor = raw_path.partition("#")
            vigente_text = ""
            oficial_text = ""

            if rel_file:
                vigente_path = self.repo_root / rel_file
                oficial_path = vigente_path.parent / "texto-oficial.md"
                if anchor:
                    vigente_text = self._get_sections(vigente_path).get(anchor, "")
                    oficial_text = self._get_sections(oficial_path).get(anchor, "")

            tributos = [str(t) for t in entry.get("tributos", []) or []]
            full_text = "\n".join(
                part
                for part in (
                    str(entry.get("norma", "")),
                    f"Artículo {entry.get('numero_articulo', '')}",
                    str(entry.get("titulo", "")),
                    str(entry.get("descripcion", "")),
                    " ".join(tributos),
                    oficial_text,
                    vigente_text,
                )
                if part
            )

            snippet_source = oficial_text or vigente_text or str(entry.get("descripcion", ""))
            snippet = " ".join(snippet_source.split())[:320]

            record = {
                "node_id": node_id,
                "id_documento": str(entry.get("id_documento", "")),
                "norma": str(entry.get("norma", "")),
                "numero_articulo": str(entry.get("numero_articulo", "")),
                "titulo": str(entry.get("titulo", "")),
                "descripcion": str(entry.get("descripcion", "")),
                "relevancia": str(entry.get("relevancia", "media")).lower(),
                "tributos": tributos,
                "path": raw_path,
                "anchor": anchor,
                "url_oficial": entry.get("url_oficial") or entry.get("source_url"),
                "snippet": snippet,
                "has_official_text": bool(oficial_text or vigente_text),
            }

            self._records.append(record)
            self._record_by_node[node_id] = record
            corpus_tokens.append(_tokenize(full_text))

        self._bm25 = BM25Scorer(corpus_tokens)

    def _matches_filters(
        self,
        record: dict[str, Any],
        tributo: str | None,
        norma: str | None,
        fecha_aplicacion: str | None,
    ) -> bool:
        if tributo is not None:
            tributo_norm = tributo.strip().lower()
            tributos_doc = {t.strip().lower() for t in record["tributos"]}
            if tributo_norm not in tributos_doc:
                return False

        if norma is not None:
            norma_norm = norma.strip().lower()
            doc_id = record["id_documento"].lower()
            norma_name = record["norma"].lower()
            if norma_norm not in doc_id and norma_norm not in norma_name:
                return False

        if fecha_aplicacion is not None:
            doc_id = record["id_documento"]
            if self.temporal_engine is not None:
                for method_name in ("is_vigente", "es_vigente", "check_vigencia"):
                    fn = getattr(self.temporal_engine, method_name, None)
                    if callable(fn):
                        if not fn(doc_id, fecha_aplicacion):
                            return False
                        break
            else:
                doc_meta = self._doc_metadata.get(doc_id)
                if doc_meta:
                    desde = str(doc_meta.get("vigencia_desde") or "0000-01-01")
                    hasta = doc_meta.get("vigencia_hasta")
                    if fecha_aplicacion < desde:
                        return False
                    if hasta is not None and fecha_aplicacion > str(hasta):
                        return False
                    if doc_meta.get("estado") == "derogada" and hasta is None:
                        return False

        return True

    def _rerank_score(
        self,
        bm25_score: float,
        max_bm25: float,
        query_norm: str,
        record: dict[str, Any],
    ) -> float:
        base = (bm25_score / max_bm25) if max_bm25 > 0.0 else 0.0
        boost = 0.0

        art_norm = _normalize_article(record["numero_articulo"])
        if art_norm and re.search(rf"\bart(?:iculo)?\.?\s*{re.escape(art_norm)}\b", query_norm):
            boost += 0.25

        titulo_norm = _strip_accents(record["titulo"].lower())
        if titulo_norm and any(tok in titulo_norm for tok in _tokenize(query_norm)):
            boost += 0.08

        if record["relevancia"] == "alta":
            boost += 0.05

        if record["node_id"] in self.graph.edges:
            boost += 0.03

        return round(base + boost, 4)

    def verificar_cita(self, norma_id: str, articulo: str) -> dict[str, Any]:
        """Verifica la existencia y trazabilidad oficial de una cita normativa."""
        norm_id = norma_id.strip().lower()
        norm_art = _normalize_article(articulo)

        matched: dict[str, Any] | None = None
        candidate_id = f"art-{norm_art}-{norm_id}"
        if candidate_id in self._record_by_node:
            matched = self._record_by_node[candidate_id]
        else:
            for rec in self._records:
                if (
                    rec["id_documento"].lower() == norm_id
                    and _normalize_article(rec["numero_articulo"]) == norm_art
                ):
                    matched = rec
                    break

        if matched is None:
            return {
                "valida": False,
                "cita": f"Art. {articulo} — {norma_id}",
                "norma_id": norma_id,
                "articulo": articulo,
                "url_oficial": None,
            }

        return {
            "valida": True,
            "cita": f"Art. {matched['numero_articulo']} — {matched['norma']}",
            "norma_id": matched["id_documento"],
            "articulo": matched["numero_articulo"],
            "titulo": matched["titulo"],
            "url_oficial": matched["url_oficial"],
            "path": matched["path"],
            "node_id": matched["node_id"],
        }

    def search(
        self,
        query: str,
        top_k: int = 5,
        tributo: str | None = None,
        norma: str | None = None,
        expand_graph: bool = True,
        fecha_aplicacion: str | None = None,
    ) -> list[dict[str, Any]]:
        """Ejecuta búsqueda híbrida BM25 + filtros + reranking + GraphRAG."""
        if not query or not query.strip() or top_k <= 0:
            return []

        query_tokens = _tokenize(query)
        if not query_tokens:
            return []

        query_norm = _strip_accents(query.lower())
        candidates: list[tuple[int, float, dict[str, Any]]] = []

        for idx, record in enumerate(self._records):
            if not self._matches_filters(record, tributo, norma, fecha_aplicacion):
                continue
            bm25_score = self._bm25.score_doc(query_tokens, idx)
            if bm25_score > 0.0:
                candidates.append((idx, bm25_score, record))

        if not candidates:
            return []

        max_bm25 = max(item[1] for item in candidates)
        reranked: list[dict[str, Any]] = []

        for _, bm25_score, record in candidates:
            final_score = self._rerank_score(bm25_score, max_bm25, query_norm, record)
            reranked.append(
                {
                    "node_id": record["node_id"],
                    "id_documento": record["id_documento"],
                    "norma": record["norma"],
                    "numero_articulo": record["numero_articulo"],
                    "titulo": record["titulo"],
                    "descripcion": record["descripcion"],
                    "tributos": list(record["tributos"]),
                    "score": final_score,
                    "bm25_score": round(bm25_score, 4),
                    "url_oficial": record["url_oficial"],
                    "path": record["path"],
                    "snippet": record["snippet"],
                }
            )

        reranked.sort(key=lambda item: (-item["score"], item["node_id"]))
        top_hits = reranked[:top_k]

        for hit in top_hits:
            if expand_graph:
                hit["related_articles"] = self.graph.get_neighbors(
                    hit["node_id"], depth=1
                )
            else:
                hit["related_articles"] = []

        return top_hits
