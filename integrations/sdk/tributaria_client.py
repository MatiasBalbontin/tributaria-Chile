"""Cliente SDK unificado para recuperación normativa, vigencias, cálculos y consultas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agents.coordinador.coordinator import TaxCoordinatorAgent
from config.settings import Settings, get_settings
from knowledge.retrieval.hybrid_search import HybridTaxRetriever
from rules.iva import calcular_iva_mensual
from rules.renta import calcular_idpc, comparar_regimenes
from temporal.engine import TemporalEngine


class TributariaClient:
    """Fachada unificada sobre recuperación híbrida, motor temporal, reglas y agente coordinador."""

    def __init__(
        self,
        repo_root: str | Path | None = None,
        retriever: HybridTaxRetriever | None = None,
        temporal_engine: TemporalEngine | None = None,
        coordinator: TaxCoordinatorAgent | None = None,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve()
            if repo_root is not None
            else Path(__file__).resolve().parents[2]
        )
        self.temporal_engine = (
            temporal_engine
            if temporal_engine is not None
            else TemporalEngine(base_dir=self.repo_root)
        )
        self.retriever = (
            retriever
            if retriever is not None
            else HybridTaxRetriever(
                repo_root=self.repo_root,
                temporal_engine=self.temporal_engine,
            )
        )
        self.coordinator = (
            coordinator
            if coordinator is not None
            else TaxCoordinatorAgent(
                repo_root=self.repo_root,
                retriever=self.retriever,
                temporal_engine=self.temporal_engine,
            )
        )

    def buscar_normativa(
        self,
        query: str,
        tributo: str | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """Busca artículos normativos relevantes usando recuperación híbrida BM25 + GraphRAG."""
        return self.retriever.search(query=query, top_k=top_k, tributo=tributo)

    def obtener_articulo(self, norma_id: str, articulo: str | int) -> dict[str, Any]:
        """Obtiene la ficha verificada y contenido disponible de un artículo específico."""
        art_str = str(articulo).strip()
        verificacion = self.retriever.verificar_cita(norma_id, art_str)
        if not verificacion.get("valida"):
            return {
                **verificacion,
                "encontrado": False,
                "contenido": "",
            }

        contenido = ""
        raw_path = str(verificacion.get("path") or "")
        rel_file, _, anchor = raw_path.partition("#")
        if rel_file and anchor:
            vigente_path = self.repo_root / rel_file
            oficial_path = vigente_path.parent / "texto-oficial.md"
            oficial_text = self.retriever._get_sections(oficial_path).get(anchor, "")
            vigente_text = self.retriever._get_sections(vigente_path).get(anchor, "")
            contenido = oficial_text or vigente_text

        return {
            **verificacion,
            "encontrado": True,
            "contenido": contenido,
        }

    def consultar_vigencia(self, norma_id: str, fecha_aplicacion: str) -> dict[str, Any]:
        """Consulta la versión vigente de una norma en una fecha ISO dada."""
        return self.temporal_engine.consultar_vigencia(norma_id, fecha_aplicacion)

    def calcular_idpc(
        self,
        renta_liquida_imponible: float,
        regimen: str,
        anio_comercial: int | None = None,
    ) -> dict[str, Any]:
        """Calcula el Impuesto de Primera Categoría (IDPC) para un régimen y año comercial."""
        anio = anio_comercial if anio_comercial is not None else get_settings(self.repo_root).default_anio_comercial
        return calcular_idpc(
            renta_liquida_imponible=renta_liquida_imponible,
            regimen=regimen,
            anio_comercial=anio,
        )

    def calcular_iva(
        self,
        debito_fiscal: float,
        credito_fiscal: float,
        remanente_anterior_utm: float = 0.0,
        valor_utm: float | None = None,
    ) -> dict[str, Any]:
        """Calcula el IVA mensual a pagar o el remanente de crédito fiscal en UTM."""
        utm = valor_utm if valor_utm is not None else get_settings(self.repo_root).operational.default_valor_utm
        return calcular_iva_mensual(
            debito_fiscal=debito_fiscal,
            credito_fiscal=credito_fiscal,
            remanente_anterior_utm=remanente_anterior_utm,
            valor_utm=utm,
        )

    def comparar_regimenes(
        self,
        ingresos_anuales_uf: float,
        utilidad_tributaria: float,
        anio_comercial: int | None = None,
    ) -> dict[str, Any]:
        """Compara elegibilidad e IDPC entre regímenes 14A, 14D3 y 14D8."""
        anio = anio_comercial if anio_comercial is not None else get_settings(self.repo_root).default_anio_comercial
        return comparar_regimenes(
            ingresos_anuales_uf=ingresos_anuales_uf,
            utilidad_tributaria=utilidad_tributaria,
            anio_comercial=anio,
        )

    def responder_consulta(
        self,
        query: str,
        fecha_aplicacion: str | None = None,
    ) -> dict[str, Any]:
        """Orquesta una consulta tributaria completa con verificación normativa y ética."""
        fecha = fecha_aplicacion or get_settings(self.repo_root).today_iso()
        return self.coordinator.responder_consulta(
            query=query,
            fecha_aplicacion=fecha,
        )
