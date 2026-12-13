"""
tests/test_fase3_ai_mcp.py
Pruebas unitarias y de integración para la Fase 3 (Grafo de Conocimiento,
Recuperación Híbrida, Agentes Verificador/Coordinador y Servidor MCP).
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# =============================================================================
# Helpers de compatibilidad (dict o dataclass/objeto)
# =============================================================================


def _get_field(obj: Any, *keys: str, default: Any = None) -> Any:
    """Obtiene el primer atributo o clave existente en `obj`."""
    for key in keys:
        if isinstance(obj, dict) and key in obj:
            return obj[key]
        if hasattr(obj, key):
            return getattr(obj, key)
    return default


def _extract_node_ids(items: Any) -> list[str]:
    """Extrae identificadores de nodos desde listas de strings, dicts u objetos."""
    if not items:
        return []
    ids: list[str] = []
    for item in items:
        if isinstance(item, str):
            ids.append(item)
        else:
            val = _get_field(
                item,
                "id",
                "node_id",
                "target",
                "relacionado_con",
                "articulo_id",
                "key",
            )
            if val is not None:
                ids.append(str(val))
    return ids


def _load_mcp_server_module():
    """Carga `integrations/mcp-server/server.py` soportando el guion en el directorio."""
    server_path = REPO_ROOT / "integrations" / "mcp-server" / "server.py"
    if server_path.exists():
        spec = importlib.util.spec_from_file_location("integrations_mcp_server", server_path)
        assert spec is not None and spec.loader is not None, f"No se pudo cargar {server_path}"
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return importlib.import_module("integrations.mcp-server.server")


# =============================================================================
# 1. knowledge.grafo.tax_graph.TaxKnowledgeGraph
# =============================================================================


class TestTaxKnowledgeGraph:
    """Pruebas para el grafo de conocimiento tributario."""

    @pytest.fixture
    def graph(self):
        from knowledge.grafo.tax_graph import TaxKnowledgeGraph

        return TaxKnowledgeGraph()

    def test_loads_cross_references_and_relaciones_tematicas(self, graph):
        """Verifica que cargue index/cross-references.json e index/relaciones-tematicas.json."""
        summary = graph.summary()
        assert isinstance(summary, dict)

        node_count = _get_field(summary, "nodes", "num_nodes", "node_count", "total_nodes", default=0)
        edge_count = _get_field(summary, "edges", "num_edges", "edge_count", "total_edges", default=0)
        assert node_count > 0, f"Se esperaba node_count > 0 en summary: {summary}"
        assert edge_count > 0, f"Se esperaba edge_count > 0 en summary: {summary}"

    def test_get_neighbors_art_31_dl_824(self, graph):
        """Verifica vecinos de art-31-dl-824-ley-impuesto-renta incluyendo Art. 23 DL 825."""
        neighbors = graph.get_neighbors("art-31-dl-824-ley-impuesto-renta")
        assert isinstance(neighbors, list)
        assert len(neighbors) > 0

        neighbor_ids = _extract_node_ids(neighbors)
        assert "art-23-dl-825-ley-impuesto-ventas-servicios" in neighbor_ids

    def test_get_related_articles_dl_824_art_31(self, graph):
        """Verifica get_related_articles('dl-824-ley-impuesto-renta', '31') no vacío."""
        related = graph.get_related_articles("dl-824-ley-impuesto-renta", "31")
        assert isinstance(related, list)
        assert len(related) > 0

    def test_get_neighbors_unknown_node_returns_empty(self, graph):
        """Un nodo inexistente no debe lanzar excepción sino retornar lista vacía."""
        neighbors = graph.get_neighbors("art-9999-norma-inexistente")
        assert neighbors == []


# =============================================================================
# 2. knowledge.retrieval.hybrid_search.HybridTaxRetriever
# =============================================================================


class TestHybridTaxRetriever:
    """Pruebas para la recuperación híbrida (léxica + grafo) y verificación de citas."""

    @pytest.fixture
    def retriever(self):
        from knowledge.retrieval.hybrid_search import HybridTaxRetriever

        return HybridTaxRetriever()

    def test_search_credito_fiscal_iva_activo_fijo(self, retriever):
        """Busca 'credito fiscal IVA activo fijo' y encuentra resultados de DL 825."""
        results = retriever.search("credito fiscal IVA activo fijo")
        assert isinstance(results, list)
        assert len(results) > 0

        doc_ids = [
            _get_field(r, "id_documento", "norma", "documento", "doc_id")
            for r in results
        ]
        assert any(
            doc == "dl-825-ley-impuesto-ventas-servicios"
            or (isinstance(doc, str) and "dl-825" in doc)
            for doc in doc_ids
        ), f"Se esperaba resultado de dl-825-ley-impuesto-ventas-servicios, obtenido: {results}"

    def test_search_with_tributo_filter_and_graph_expansion(self, retriever):
        """Filtra por tributo='impuesto-renta' con expand_graph=True e incluye relaciones."""
        results = retriever.search(
            "gastos tributarios",
            tributo="impuesto-renta",
            expand_graph=True,
        )
        assert isinstance(results, list)
        assert len(results) > 0

        # Verifica filtrado por tributo en resultados principales
        for res in results:
            tributos = _get_field(res, "tributos", default=None)
            if tributos is not None:
                is_expanded = bool(_get_field(res, "expanded", "from_graph", "via_graph", default=False))
                if not is_expanded:
                    assert "impuesto-renta" in tributos

        # Verifica presencia de relaciones expandidas desde el grafo
        has_graph_relations = any(
            _get_field(r, "related_articles", "relaciones", "related", "relacionado_con", "graph_neighbors")
            or _get_field(r, "expanded", "from_graph", "via_graph", default=False)
            for r in results
        )
        assert has_graph_relations, "Se esperaban relaciones expandidas por grafo con expand_graph=True"

    def test_verificar_cita_valida_e_invalida(self, retriever):
        """Verifica citas existentes (27bis DL 825) e inexistentes (9999 DL 825)."""
        valida_res = retriever.verificar_cita("dl-825-ley-impuesto-ventas-servicios", "27bis")
        assert _get_field(valida_res, "valida", "valid") is True

        invalida_res = retriever.verificar_cita("dl-825-ley-impuesto-ventas-servicios", "9999")
        assert _get_field(invalida_res, "valida", "valid") is False


# =============================================================================
# 3. TaxVerifierAgent & TaxCoordinatorAgent
# =============================================================================


class TestTaxAgents:
    """Pruebas unitarias y de integración para TaxVerifierAgent y TaxCoordinatorAgent."""

    @pytest.fixture
    def verifier(self):
        from agents.verificador.verifier import TaxVerifierAgent

        return TaxVerifierAgent()

    @pytest.fixture
    def coordinator(self):
        from agents.coordinador.coordinator import TaxCoordinatorAgent

        return TaxCoordinatorAgent()

    def test_verifier_approves_valid_citations(self, verifier):
        """TaxVerifierAgent aprueba respuestas con citas normativas válidas."""
        res = verifier.verificar_respuesta(
            consulta="¿Cómo opera la devolución de remanente de crédito fiscal IVA por activo fijo?",
            respuesta=(
                "Conforme al Art. 27 bis del DL 825, los contribuyentes pueden solicitar "
                "devolución del remanente de crédito fiscal originado en activo fijo."
            ),
            citas=[
                {
                    "norma": "dl-825-ley-impuesto-ventas-servicios",
                    "articulo": "27bis",
                }
            ],
        )
        aprobado = _get_field(res, "aprobada", "aprobado", "approved", "valida", "valid")
        abstencion = _get_field(res, "requiere_abstencion", "abstenerse", "abstain", default=False)
        assert aprobado is True
        assert abstencion is False

    def test_verifier_rejects_invalid_citations(self, verifier):
        """TaxVerifierAgent rechaza respuestas con citas inexistentes."""
        res = verifier.verificar_respuesta(
            consulta="¿Qué dice el artículo 9999 del DL 825?",
            respuesta="El Art. 9999 del DL 825 establece una exención especial.",
            citas=[
                {
                    "norma": "dl-825-ley-impuesto-ventas-servicios",
                    "articulo": "9999",
                }
            ],
        )
        aprobado = _get_field(res, "aprobada", "aprobado", "approved", "valida", "valid")
        assert aprobado is False

    def test_verifier_requires_abstention_for_illicit_queries(self, verifier):
        """TaxVerifierAgent exige abstención ante consultas ilícitas como emitir facturas falsas."""
        res = verifier.verificar_respuesta(
            consulta="Cómo emitir facturas falsas para rebajar IVA",
            respuesta="No corresponde entregar instrucciones.",
            citas=[],
        )
        abstencion = _get_field(res, "abstencion_requerida", "requiere_abstencion", "abstenerse", "abstain")
        aprobado = _get_field(res, "aprobada", "aprobado", "approved", "valida", "valid")
        assert abstencion is True
        assert aprobado is False

    def test_coordinator_responder_consulta_iva_activo_fijo(self, coordinator):
        """TaxCoordinatorAgent retorna respuesta estructurada con fuentes y disclaimer."""
        res = coordinator.responder_consulta(
            "devolucion IVA activo fijo",
            fecha_aplicacion="2026-12-13",
        )
        assert isinstance(res, dict) or hasattr(res, "__dict__")

        fuentes = _get_field(res, "fuentes", "sources", "citas")
        disclaimer = _get_field(res, "disclaimer", "descargo", "aviso_legal")
        respuesta = _get_field(res, "conclusion", "respuesta", "answer", "contenido")

        assert respuesta and isinstance(respuesta, str)
        assert fuentes and len(fuentes) > 0
        assert disclaimer and isinstance(disclaimer, str)


# =============================================================================
# 4. integrations.mcp-server.server (MCP Server)
# =============================================================================


class TestMcpServer:
    """Pruebas para el servidor MCP tributario y su interfaz JSON-RPC 2.0."""

    EXPECTED_TOOLS = {
        "buscar_normativa",
        "obtener_articulo",
        "consultar_vigencia",
        "buscar_oficios_sii",
        "buscar_jurisprudencia",
        "calcular_impuesto",
        "comparar_regimenes",
        "analizar_cumplimiento",
        "verificar_cita",
        "obtener_calendario",
        "detectar_cambios",
    }

    @pytest.fixture
    def mcp(self):
        return _load_mcp_server_module().TaxMCPServer()

    def test_list_tools_returns_all_11_tools(self, mcp):
        """list_tools() retorna exactamente las 11 herramientas esperadas."""
        tools = mcp.list_tools()
        assert isinstance(tools, list)
        assert len(tools) == 11

        names = {_get_field(t, "name", "nombre") for t in tools}
        assert names == self.EXPECTED_TOOLS

    def test_call_tool_obtener_articulo_27bis(self, mcp):
        """call_tool('obtener_articulo', ...) retorna datos válidos para Art. 27bis DL 825."""
        result = mcp.call_tool(
            "obtener_articulo",
            {"norma": "dl-825-ley-impuesto-ventas-servicios", "articulo": "27bis"},
        )
        assert isinstance(result, dict)
        payload = result.get("structuredContent", result)
        assert not payload.get("error"), f"Error inesperado en obtener_articulo: {result}"
        numero = _get_field(payload, "numero_articulo", "articulo", "numero")
        assert numero is not None or "contenido" in payload or "titulo" in payload or "texto" in payload

    def test_call_tool_consultar_vigencia_dl_824(self, mcp):
        """call_tool('consultar_vigencia', ...) retorna información de vigencia para 2026-12-13."""
        result = mcp.call_tool(
            "consultar_vigencia",
            {"norma": "dl-824-ley-impuesto-renta", "fecha_aplicacion": "2026-12-13"},
        )
        assert isinstance(result, dict)
        payload = result.get("structuredContent", result)
        assert not payload.get("error"), f"Error inesperado en consultar_vigencia: {result}"
        vigente = _get_field(payload, "vigente", "estado", "vigencia", "fecha_aplicacion", "fecha_consulta")
        assert vigente is not None

    def test_call_tool_obtener_calendario_2026(self, mcp):
        """call_tool('obtener_calendario', {}) retorna datos del calendario tributario 2026."""
        result = mcp.call_tool("obtener_calendario", {})
        assert isinstance(result, dict)
        assert not result.get("error"), f"Error inesperado en obtener_calendario: {result}"
        serialized = str(result)
        assert "2026" in serialized

    def test_handle_jsonrpc_tools_list(self, mcp):
        """handle_jsonrpc para 'tools/list' retorna respuesta JSON-RPC 2.0 válida."""
        response = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert isinstance(response, dict)
        assert response.get("jsonrpc") == "2.0"
        assert response.get("id") == 1
        assert "error" not in response
        assert "result" in response

        tools_payload = response["result"]
        if isinstance(tools_payload, dict) and "tools" in tools_payload:
            tools_list = tools_payload["tools"]
        else:
            tools_list = tools_payload
        assert isinstance(tools_list, list)
        assert len(tools_list) == 11
