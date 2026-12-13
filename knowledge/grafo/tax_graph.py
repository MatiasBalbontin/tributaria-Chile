"""Grafo de conocimiento normativo tributario de Chile (Fase 3)."""

from __future__ import annotations

import json
import re
from collections import Counter, deque
from pathlib import Path
from typing import Any

STANDARD_RELATION_TYPES: frozenset[str] = frozenset(
    {
        "MODIFICA",
        "DEROGA",
        "INTERPRETA",
        "REGLAMENTA",
        "EXCEPTUA",
        "REMITE_A",
        "COMPLEMENTA",
        "APLICA_A",
    }
)


def _normalize_article(articulo: str) -> str:
    """Normaliza identificadores de artículo (ej. 'Art. 4 bis' -> '4bis')."""
    text = str(articulo).strip().lower()
    text = re.sub(r"^(art[íi]culo|art\.?)\s*", "", text)
    text = re.sub(r"\s+", "", text)
    return text


class TaxKnowledgeGraph:
    """Grafo dirigido de relaciones normativas entre artículos tributarios."""

    def __init__(
        self,
        repo_root: str | Path | None = None,
        cross_refs_path: str | Path | None = None,
        relaciones_path: str | Path | None = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve()
            if repo_root is not None
            else Path(__file__).resolve().parent.parent.parent
        )
        self.cross_refs_path = (
            Path(cross_refs_path)
            if cross_refs_path is not None
            else self.repo_root / "index" / "cross-references.json"
        )
        self.relaciones_path = (
            Path(relaciones_path)
            if relaciones_path is not None
            else self.repo_root / "index" / "relaciones-tematicas.json"
        )

        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, list[dict[str, Any]]] = {}
        self._load_data()

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}

    def _add_edge(
        self,
        source_id: str,
        target_id: str,
        tipo: str,
        respaldo: str = "",
    ) -> None:
        tipo_norm = str(tipo).strip().upper()
        if tipo_norm not in STANDARD_RELATION_TYPES:
            raise ValueError(
                f"Tipo de relación no soportado '{tipo}'. "
                f"Permitidos: {sorted(STANDARD_RELATION_TYPES)}"
            )

        bucket = self.edges.setdefault(source_id, [])
        for existing in bucket:
            if existing["target_id"] == target_id and existing["tipo"] == tipo_norm:
                return

        bucket.append(
            {
                "source_id": source_id,
                "target_id": target_id,
                "tipo": tipo_norm,
                "respaldo": respaldo,
            }
        )

    def _load_data(self) -> None:
        cross_refs = self._load_json(self.cross_refs_path)
        relaciones = self._load_json(self.relaciones_path)

        for node_id, meta in cross_refs.items():
            if not isinstance(meta, dict):
                continue
            self.nodes[node_id] = dict(meta)

            detalladas = meta.get("relaciones_detalladas", [])
            if isinstance(detalladas, list):
                for rel in detalladas:
                    if not isinstance(rel, dict):
                        continue
                    target = rel.get("relacionado_con")
                    tipo = rel.get("tipo", "REMITE_A")
                    if target:
                        self._add_edge(
                            node_id,
                            str(target),
                            str(tipo),
                            str(rel.get("respaldo", "")),
                        )

            for target in meta.get("relacionado_con", []) or []:
                if target:
                    self._add_edge(node_id, str(target), "REMITE_A", "")

        for source_id, rel_list in relaciones.items():
            if not isinstance(rel_list, list):
                continue
            for rel in rel_list:
                if not isinstance(rel, dict):
                    continue
                target = rel.get("relacionado_con")
                tipo = rel.get("tipo", "REMITE_A")
                if target:
                    self._add_edge(
                        source_id,
                        str(target),
                        str(tipo),
                        str(rel.get("respaldo", "")),
                    )

        for source_id in list(self.edges):
            self.edges[source_id].sort(
                key=lambda e: (e["target_id"], e["tipo"])
            )

    def _format_neighbor(
        self,
        edge: dict[str, Any],
        depth: int,
    ) -> dict[str, Any]:
        target_id = edge["target_id"]
        meta = self.nodes.get(target_id, {})
        return {
            "node_id": target_id,
            "source_id": edge["source_id"],
            "tipo": edge["tipo"],
            "respaldo": edge.get("respaldo", ""),
            "depth": depth,
            "id_documento": meta.get("id_documento"),
            "norma": meta.get("norma"),
            "numero_articulo": meta.get("numero_articulo"),
            "titulo": meta.get("titulo"),
            "url_oficial": meta.get("url_oficial") or meta.get("source_url"),
            "path": meta.get("path"),
        }

    def get_neighbors(
        self,
        node_id: str,
        relation_type: str | None = None,
        depth: int = 1,
    ) -> list[dict[str, Any]]:
        """Retorna vecinos alcanzables desde node_id hasta profundidad depth."""
        if depth < 1:
            return []

        tipo_filtro: str | None = None
        if relation_type is not None:
            tipo_filtro = relation_type.strip().upper()
            if tipo_filtro not in STANDARD_RELATION_TYPES:
                raise ValueError(
                    f"Tipo de relación no soportado '{relation_type}'. "
                    f"Permitidos: {sorted(STANDARD_RELATION_TYPES)}"
                )

        visited: set[str] = {node_id}
        queue: deque[tuple[str, int]] = deque([(node_id, 0)])
        results: list[dict[str, Any]] = []

        while queue:
            current_id, current_depth = queue.popleft()
            if current_depth >= depth:
                continue

            for edge in self.edges.get(current_id, []):
                if tipo_filtro is not None and edge["tipo"] != tipo_filtro:
                    continue

                target_id = edge["target_id"]
                next_depth = current_depth + 1
                results.append(self._format_neighbor(edge, depth=next_depth))

                if target_id not in visited:
                    visited.add(target_id)
                    queue.append((target_id, next_depth))

        results.sort(
            key=lambda item: (item["depth"], item["node_id"], item["tipo"])
        )
        return results

    def _resolve_node_id(self, norma_id: str, articulo: str) -> str | None:
        norm_art = _normalize_article(articulo)
        norm_id = norma_id.strip().lower()

        candidate = f"art-{norm_art}-{norm_id}"
        if candidate in self.nodes or candidate in self.edges:
            return candidate

        for node_id, meta in self.nodes.items():
            doc_id = str(meta.get("id_documento", "")).lower()
            art_num = _normalize_article(str(meta.get("numero_articulo", "")))
            if doc_id == norm_id and art_num == norm_art:
                return node_id

        return None

    def get_related_articles(self, norma_id: str, articulo: str) -> list[dict[str, Any]]:
        """Retorna artículos relacionados directamente con (norma_id, articulo)."""
        node_id = self._resolve_node_id(norma_id, articulo)
        if node_id is None:
            return []
        return self.get_neighbors(node_id, depth=1)

    def summary(self) -> dict[str, Any]:
        """Retorna estadísticas resumidas del grafo normativo."""
        relation_counts: Counter[str] = Counter()
        total_edges = 0
        for edge_list in self.edges.values():
            for edge in edge_list:
                relation_counts[edge["tipo"]] += 1
                total_edges += 1

        documentos = sorted(
            {
                str(meta["id_documento"])
                for meta in self.nodes.values()
                if meta.get("id_documento")
            }
        )

        return {
            "total_nodes": len(self.nodes),
            "total_edges": total_edges,
            "nodes_with_relations": len(self.edges),
            "relation_types": dict(sorted(relation_counts.items())),
            "supported_relation_types": sorted(STANDARD_RELATION_TYPES),
            "documentos": documentos,
        }
