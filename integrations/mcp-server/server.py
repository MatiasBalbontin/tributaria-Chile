"""Servidor MCP (JSON-RPC 2.0) con 11 herramientas tributarias chilenas."""

from __future__ import annotations

import inspect
import json
import math
import re
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.coordinador.coordinator import TaxCoordinatorAgent  # noqa: E402
from agents.verificador.verifier import MANDATORY_DISCLAIMER, TaxVerifierAgent  # noqa: E402
from config.settings import Settings, get_settings  # noqa: E402
from utils.exceptions import (  # noqa: E402
    AccesoRutaDenegadoError,
    CorpusInconsistenteError,
    FechaInvalidaError,
    NormaNotFoundError,
    ParametroInvalidoError,
    PeriodoSinTasaError,
    RateLimitExceededError,
    RegimenInvalidoError,
    TributariaChileError,
    validate_iso_date,
)
from utils.logging_config import get_json_logger  # noqa: E402


_GRAPH_SINGLETON_LOCK = threading.Lock()
_GRAPH_SINGLETONS: dict[Path, Any] = {}


def _load_tax_graph(repo_root: Path) -> Any | None:
    """Importa lazily y mantiene singleton thread-safe de TaxKnowledgeGraph por repo_root."""
    resolved = repo_root.resolve()
    cached = _GRAPH_SINGLETONS.get(resolved)
    if cached is not None:
        return cached
    with _GRAPH_SINGLETON_LOCK:
        cached = _GRAPH_SINGLETONS.get(resolved)
        if cached is not None:
            return cached
        try:
            from knowledge.grafo.tax_graph import TaxKnowledgeGraph

            try:
                instance = TaxKnowledgeGraph(repo_root=resolved)
            except TypeError:
                instance = TaxKnowledgeGraph()
            _GRAPH_SINGLETONS[resolved] = instance
            return instance
        except ImportError:
            return None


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


def _load_temporal_engine(repo_root: Path, settings: Settings | None = None) -> Any | None:
    """Importa lazily TemporalEngine desde temporal.engine."""
    try:
        from temporal.engine import TemporalEngine

        return TemporalEngine(base_dir=repo_root, settings=settings)
    except ImportError:
        return None


def _build_allowed_rule_registry() -> dict[str, Callable[..., Any]]:
    """Registro estático (whitelist) de funciones de cálculo permitidas."""
    registry: dict[str, Callable[..., Any]] = {}
    try:
        from rules.iva.calculadora_iva import calcular_iva_mensual

        registry["calcular_iva_mensual"] = calcular_iva_mensual
    except ImportError:
        pass
    try:
        from rules.renta.calculadora_renta import (
            calcular_gasto_rechazado,
            calcular_idpc,
            calcular_ppm_obligatorio,
            comparar_regimenes,
        )

        registry["calcular_idpc"] = calcular_idpc
        registry["comparar_regimenes"] = comparar_regimenes
        registry["calcular_ppm_obligatorio"] = calcular_ppm_obligatorio
        registry["calcular_gasto_rechazado"] = calcular_gasto_rechazado
    except ImportError:
        pass
    return registry


_ALLOWED_RULE_MODULES = frozenset(
    {
        "rules.iva.calculadora_iva",
        "rules.renta.calculadora_renta",
        "rules.cumplimiento.calculadora_cumplimiento",
    }
)
_ALLOWED_RULE_FUNCTIONS: dict[str, Callable[..., Any]] = _build_allowed_rule_registry()


def _invoke_rule(
    module_or_name: Any | None,
    fn_names: tuple[str, ...],
    kwargs: dict[str, Any],
) -> Any | None:
    """Invoca únicamente funciones registradas en la whitelist estática."""
    if isinstance(module_or_name, str) and module_or_name not in _ALLOWED_RULE_MODULES:
        raise ParametroInvalidoError(
            f"Módulo de reglas no permitido: '{module_or_name}'.",
            details={"module": module_or_name},
        )
    for fn_name in fn_names:
        fn = _ALLOWED_RULE_FUNCTIONS.get(fn_name)
        if fn is None or not callable(fn):
            continue
        sig = inspect.signature(fn)
        accepted = {k: v for k, v in kwargs.items() if k in sig.parameters}
        if accepted:
            return fn(**accepted)
    return None


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9áéíóúñ]+", text.lower())
        if len(tok) > 2
    }


_NORMA_ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{0,127}$")
_ARTICULO_RE = re.compile(r"^[a-zA-Z0-9\-_.°º\s]{1,64}$")
_TRIBUTO_RE = re.compile(r"^[a-zA-Z0-9_\-\s]{1,64}$")


def _sanitize_str(
    value: Any,
    field_name: str,
    *,
    required: bool = False,
    max_len: int = 1000,
    pattern: re.Pattern[str] | None = None,
    default: str | None = None,
) -> str | None:
    if value is None:
        if required:
            raise ParametroInvalidoError(f"El parámetro '{field_name}' es obligatorio.")
        return default
    if not isinstance(value, str):
        raise ParametroInvalidoError(
            f"El parámetro '{field_name}' debe ser string, recibido {type(value).__name__}."
        )
    if "\x00" in value:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' contiene caracteres nulos.")
    cleaned = value.strip()
    if required and not cleaned:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' no puede estar vacío.")
    if len(cleaned) > max_len:
        raise ParametroInvalidoError(
            f"El parámetro '{field_name}' excede la longitud máxima ({max_len})."
        )
    if cleaned and pattern is not None and not pattern.match(cleaned):
        raise ParametroInvalidoError(
            f"El parámetro '{field_name}' contiene caracteres o formato no permitido."
        )
    return cleaned if cleaned or required else default


def _sanitize_int(
    value: Any,
    field_name: str,
    *,
    default: int | None = None,
    min_val: int | None = None,
    max_val: int | None = None,
) -> int | None:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ParametroInvalidoError(
            f"El parámetro '{field_name}' debe ser entero, recibido {type(value).__name__}."
        )
    if min_val is not None and value < min_val:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' debe ser >= {min_val}.")
    if max_val is not None and value > max_val:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' debe ser <= {max_val}.")
    return value


def _sanitize_float(
    value: Any,
    field_name: str,
    *,
    default: float | None = None,
    min_val: float | None = None,
    max_val: float | None = None,
) -> float | None:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParametroInvalidoError(
            f"El parámetro '{field_name}' debe ser numérico, recibido {type(value).__name__}."
        )
    num = float(value)
    if not math.isfinite(num):
        raise ParametroInvalidoError(f"El parámetro '{field_name}' debe ser finito.")
    if min_val is not None and num < min_val:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' debe ser >= {min_val}.")
    if max_val is not None and num > max_val:
        raise ParametroInvalidoError(f"El parámetro '{field_name}' debe ser <= {max_val}.")
    return num


class TaxMCPServer:
    """Implementación MCP (JSON-RPC 2.0) para consulta y análisis tributario chileno."""

    PROTOCOL_VERSION = "2024-11-05"
    SERVER_NAME = "tributaria-chile-mcp"
    SERVER_VERSION = "0.2.0"

    def __init__(
        self,
        repo_root: Path | str | None = None,
        coordinator: TaxCoordinatorAgent | None = None,
        verifier: TaxVerifierAgent | None = None,
        graph: Any | None = None,
        retriever: Any | None = None,
        temporal_engine: Any | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings(repo_root=repo_root)
        self.repo_root = (
            Path(repo_root).resolve() if repo_root else self.settings.paths.repo_root
        )
        self.PROTOCOL_VERSION = self.settings.operational.mcp_protocol_version
        self.SERVER_NAME = self.settings.operational.mcp_server_name
        self.SERVER_VERSION = self.settings.operational.mcp_server_version
        self.logger = get_json_logger(
            "tributaria_chile.mcp",
            level=self.settings.operational.log_level,
        )
        self._closed: bool = False
        self._rate_lock = threading.Lock()
        self._resource_lock = threading.Lock()
        self._json_cache_lock = threading.RLock()
        self._json_cache: dict[Path, tuple[tuple[int, int, int, int], float, Any]] = {}
        self._use_cache: bool = True
        self._session_requests: dict[str, deque[float]] = defaultdict(deque)
        self._graph = graph
        self._retriever = retriever
        self._temporal_engine = temporal_engine
        self.verifier = verifier or TaxVerifierAgent(
            repo_root=self.repo_root,
            temporal_engine=temporal_engine,
        )
        self.coordinator = coordinator or TaxCoordinatorAgent(
            repo_root=self.repo_root,
            retriever=retriever,
            temporal_engine=temporal_engine,
            verifier=self.verifier,
        )
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "buscar_normativa": self._tool_buscar_normativa,
            "obtener_articulo": self._tool_obtener_articulo,
            "consultar_vigencia": self._tool_consultar_vigencia,
            "buscar_oficios_sii": self._tool_buscar_oficios_sii,
            "buscar_jurisprudencia": self._tool_buscar_jurisprudencia,
            "calcular_impuesto": self._tool_calcular_impuesto,
            "comparar_regimenes": self._tool_comparar_regimenes,
            "analizar_cumplimiento": self._tool_analizar_cumplimiento,
            "verificar_cita": self._tool_verificar_cita,
            "obtener_calendario": self._tool_obtener_calendario,
            "detectar_cambios": self._tool_detectar_cambios,
        }

    @property
    def graph(self) -> Any | None:
        if self._graph is None:
            with self._resource_lock:
                if self._graph is None:
                    self._graph = _load_tax_graph(self.repo_root)
        return self._graph

    @property
    def retriever(self) -> Any | None:
        if self._retriever is None:
            with self._resource_lock:
                if self._retriever is None:
                    self._retriever = _load_hybrid_retriever(self.repo_root)
        return self._retriever

    @property
    def temporal_engine(self) -> Any | None:
        if self._temporal_engine is None:
            with self._resource_lock:
                if self._temporal_engine is None:
                    self._temporal_engine = _load_temporal_engine(self.repo_root, settings=self.settings)
        return self._temporal_engine

    def close(self, reason: str = "closed") -> None:
        """Cierra el servidor ante errores de estado no recuperables."""
        self._closed = True
        self.logger.error("mcp_server_closed", extra={"status": "closed", "error_type": reason})

    def _check_rate_limit(self, session_id: str = "default") -> None:
        max_req = self.settings.operational.rate_limit_max_requests
        window = self.settings.operational.rate_limit_window_seconds
        now = time.monotonic()
        with self._rate_lock:
            q = self._session_requests[session_id]
            while q and (now - q[0]) > window:
                q.popleft()
            if len(q) >= max_req:
                raise RateLimitExceededError(
                    "Límite de solicitudes por sesión excedido. Intente más tarde.",
                    details={"session_id": session_id},
                )
            q.append(now)

    def _resolve_safe_path(self, raw_path: str | Path) -> Path:
        """Valida rutas contra la whitelist de directorios base sin traversal ni symlinks externos."""
        raw_str = str(raw_path).strip()
        if not raw_str or "\x00" in raw_str:
            raise AccesoRutaDenegadoError("Ruta inválida o vacía.")
        if raw_str.startswith("~"):
            raise AccesoRutaDenegadoError("No se permiten rutas de directorio personal (~).")

        candidate = Path(raw_str)
        if candidate.is_absolute():
            # Solo acepta rutas absolutas si resuelven dentro de repo_root + whitelist
            resolved = candidate.resolve()
        else:
            if ".." in candidate.parts:
                raise AccesoRutaDenegadoError("Path traversal ('..') rechazado.")
            joined = self.repo_root / candidate
            # Verificar cada componente existente por si hay symlinks que apunten fuera
            cur = self.repo_root
            for part in candidate.parts:
                cur = cur / part
                if cur.is_symlink():
                    link_target = cur.resolve()
                    if not link_target.is_relative_to(self.repo_root):
                        raise AccesoRutaDenegadoError("Symlink fuera de la raíz del proyecto rechazado.")
            resolved = joined.resolve()

        if not resolved.is_relative_to(self.repo_root):
            raise AccesoRutaDenegadoError("Ruta resuelta fuera de la raíz del proyecto.")

        allowed_bases = tuple(b.resolve() for b in self.settings.paths.allowed_mcp_base_dirs())
        if not any(resolved == base or resolved.is_relative_to(base) for base in allowed_bases):
            raise AccesoRutaDenegadoError(
                "Ruta fuera de los directorios permitidos (normativa/, index/, data/, monitoring/, rules/)."
            )
        return resolved

    def _read_json(self, relative_path: str | Path) -> Any:
        target = self._resolve_safe_path(relative_path)
        if not target.exists():
            return {}
        if not self._use_cache:
            with target.open("r", encoding="utf-8") as fh:
                return json.load(fh)

        st_t = target.stat()
        hashes_path = self.settings.paths.hashes_file
        st_h = hashes_path.stat() if hashes_path.exists() else None
        sig = (
            st_t.st_mtime_ns,
            st_t.st_size,
            st_h.st_mtime_ns if st_h else 0,
            st_h.st_size if st_h else 0,
        )
        now = time.monotonic()
        ttl = self.settings.operational.cache_ttl_seconds
        with self._json_cache_lock:
            cached = self._json_cache.get(target)
            if cached is not None and cached[0] == sig and (ttl == 0 or (now - cached[1]) <= ttl):
                return cached[2]
            with target.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            self._json_cache[target] = (sig, now, data)
            return data

    def _resolve_propyme_rate(self, anio: int) -> tuple[float, dict[str, str]]:
        """Obtiene tasa Pro Pyme y cita legal desde TemporalEngine sin hardcodear años."""
        default_cita = {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14"}
        if self.temporal_engine is not None:
            try:
                info = self.temporal_engine.obtener_tasa_idpc("14D3", anio)
                tasa = float(info["tasa"])
                base_legal = str(info.get("base_legal", "")).lower()
                if "circular" in base_legal and "53" in base_legal:
                    default_cita = {"norma_id": "circular-53-2025-pro-pyme", "articulo": "1"}
                return tasa, default_cita
            except Exception:
                pass
        return 0.25, default_cita

    def list_tools(self) -> list[dict[str, Any]]:
        """Retorna el catálogo de las 11 herramientas MCP registradas."""
        return [
            {
                "name": "buscar_normativa",
                "description": "Busca leyes, decretos leyes y artículos tributarios chilenos.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Consulta normativa."},
                        "tributo": {"type": "string", "description": "Filtro opcional de tributo."},
                        "top_k": {"type": "integer", "default": 5},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "obtener_articulo",
                "description": "Obtiene metadatos y texto de un artículo específico.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "norma_id": {"type": "string"},
                        "articulo": {"type": "string"},
                    },
                    "required": ["norma_id", "articulo"],
                },
            },
            {
                "name": "consultar_vigencia",
                "description": "Consulta la vigencia temporal de una norma o artículo en una fecha.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "norma_id": {"type": "string"},
                        "articulo": {"type": "string"},
                        "fecha": {"type": "string", "default": self.settings.today_iso()},
                    },
                    "required": ["norma_id"],
                },
            },
            {
                "name": "buscar_oficios_sii",
                "description": "Busca circulares, resoluciones y oficios del SII.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "anio": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "buscar_jurisprudencia",
                "description": "Busca jurisprudencia administrativa SII y criterios TTA.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "materia": {"type": "string"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "calcular_impuesto",
                "description": (
                    "Calcula impuestos chilenos (iva, idpc_general, idpc_propyme, "
                    "igc, segunda_categoria, impuesto_adicional, ppm)."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "tipo_impuesto": {"type": "string"},
                        "monto_clp": {"type": "number"},
                        "anio_comercial": {"type": "integer", "default": self.settings.default_anio_comercial},
                        "utm_clp": {"type": "number", "default": 67294},
                    },
                    "required": ["tipo_impuesto", "monto_clp"],
                },
            },
            {
                "name": "comparar_regimenes",
                "description": "Compara regímenes Art. 14 A, 14 D N° 3 y 14 D N° 8 LIR.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "utilidad_clp": {"type": "number"},
                        "ingresos_anuales_uf": {"type": "number", "default": 25000},
                        "retiros_clp": {"type": "number", "default": 0},
                        "anio_comercial": {"type": "integer", "default": self.settings.default_anio_comercial},
                    },
                    "required": ["utilidad_clp"],
                },
            },
            {
                "name": "analizar_cumplimiento",
                "description": "Analiza obligaciones de cumplimiento y riesgos tributarios.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "escenario": {"type": "string"},
                        "fecha_aplicacion": {"type": "string", "default": self.settings.today_iso()},
                    },
                    "required": ["escenario"],
                },
            },
            {
                "name": "verificar_cita",
                "description": "Verifica existencia y vigencia de una cita (norma_id, articulo).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "norma_id": {"type": "string"},
                        "articulo": {"type": "string"},
                        "fecha_aplicacion": {"type": "string"},
                    },
                    "required": ["norma_id", "articulo"],
                },
            },
            {
                "name": "obtener_calendario",
                "description": "Retorna el calendario tributario (F29, F22, F50) y vigencias.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "anio": {"type": "integer", "default": self.settings.current_year},
                        "mes": {"type": "integer"},
                    },
                },
            },
            {
                "name": "detectar_cambios",
                "description": "Detecta cambios normativos y vigencias diferidas en el corpus.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "desde": {"type": "string"},
                    },
                },
            },
        ]

    # ------------------------------------------------------------------
    # Implementación de las 11 herramientas MCP
    # ------------------------------------------------------------------

    def _tool_buscar_normativa(self, args: dict[str, Any]) -> dict[str, Any]:
        query = _sanitize_str(args.get("query"), "query", required=True, max_len=1000) or ""
        tributo = _sanitize_str(
            args.get("tributo"), "tributo", max_len=64, pattern=_TRIBUTO_RE
        )
        top_k = _sanitize_int(args.get("top_k"), "top_k", default=5, min_val=1, max_val=50) or 5

        results = self.coordinator._retrieve_context(query, top_k=top_k * 2)
        if tributo:
            cross_refs = self._read_json("index/cross-references.json")
            filtered = []
            for item in results:
                ref = cross_refs.get(item.get("ref_key", ""), {})
                if tributo in ref.get("tributos", []):
                    filtered.append(item)
            results = filtered

        return {
            "query": query,
            "tributo": tributo,
            "total": len(results[:top_k]),
            "resultados": results[:top_k],
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_obtener_articulo(self, args: dict[str, Any]) -> dict[str, Any]:
        norma_raw = args.get("norma_id") if args.get("norma_id") is not None else args.get("norma")
        norma_id = _sanitize_str(
            norma_raw, "norma_id", required=True, max_len=128, pattern=_NORMA_ID_RE
        ) or ""
        articulo = _sanitize_str(
            args.get("articulo"), "articulo", required=True, max_len=64, pattern=_ARTICULO_RE
        ) or ""

        key, entry = self.verifier._buscar_en_cross_refs(norma_id, articulo)
        if entry is None:
            return {
                "encontrado": False,
                "norma_id": norma_id,
                "articulo": articulo,
                "motivo": "Artículo no encontrado en index/cross-references.json.",
                "disclaimer": MANDATORY_DISCLAIMER,
            }

        raw_path = str(entry.get("path", "")).split("#")[0]
        texto_extracto = ""
        if raw_path:
            md_file = self._resolve_safe_path(raw_path)
            if md_file.exists():
                content = md_file.read_text(encoding="utf-8")
                anchor = str(entry.get("path", "")).split("#")[-1]
                pattern = re.compile(
                    rf"(##+[^\n]*{re.escape(anchor)}[^\n]*\n.*?)(?=\n##+\s|\Z)",
                    re.DOTALL | re.IGNORECASE,
                )
                match = pattern.search(content)
                if match:
                    texto_extracto = match.group(1).strip()[:2000]
                else:
                    art_num = re.escape(str(entry.get("numero_articulo", articulo)))
                    fallback_pat = re.compile(
                        rf"(##+[^\n]*Art[ií]culo\s+{art_num}\b[^\n]*\n.*?)(?=\n##+\s|\Z)",
                        re.DOTALL | re.IGNORECASE,
                    )
                    m2 = fallback_pat.search(content)
                    if m2:
                        texto_extracto = m2.group(1).strip()[:2000]

        return {
            "encontrado": True,
            "ref_key": key,
            "norma_id": entry.get("id_documento", norma_id),
            "norma": entry.get("norma"),
            "articulo": entry.get("numero_articulo", articulo),
            "titulo": entry.get("titulo"),
            "descripcion": entry.get("descripcion"),
            "path": entry.get("path"),
            "url_oficial": entry.get("url_oficial"),
            "relacionado_con": entry.get("relacionado_con", []),
            "texto_extracto": texto_extracto,
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_consultar_vigencia(self, args: dict[str, Any]) -> dict[str, Any]:
        norma_raw = args.get("norma_id") if args.get("norma_id") is not None else args.get("norma")
        norma_id = _sanitize_str(
            norma_raw, "norma_id", required=True, max_len=128, pattern=_NORMA_ID_RE
        ) or ""
        articulo = _sanitize_str(
            args.get("articulo"), "articulo", max_len=64, pattern=_ARTICULO_RE
        )
        fecha_raw = args.get("fecha") if args.get("fecha") is not None else args.get("fecha_aplicacion")
        fecha = _sanitize_str(
            fecha_raw, "fecha", max_len=32, default=self.settings.today_iso()
        ) or self.settings.today_iso()
        validate_iso_date(fecha, "fecha")

        if articulo:
            res = self.verifier.verificar_cita(
                norma_id=norma_id,
                articulo=str(articulo),
                fecha_aplicacion=fecha,
            )
            res["fecha_consulta"] = fecha
            res["disclaimer"] = MANDATORY_DISCLAIMER
            return res

        vigente, motivo = self.verifier._verificar_vigencia_temporal(
            norma_id=norma_id,
            articulo="",
            fecha_aplicacion=fecha,
        )
        meta = self.verifier._load_metadata_by_id().get(norma_id, {})
        return {
            "norma_id": norma_id,
            "fecha_consulta": fecha,
            "vigente": vigente,
            "estado": meta.get("estado", "desconocido"),
            "vigencia_desde": meta.get("vigencia_desde"),
            "vigencia_hasta": meta.get("vigencia_hasta"),
            "motivo": motivo,
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_buscar_oficios_sii(self, args: dict[str, Any]) -> dict[str, Any]:
        query = _sanitize_str(args.get("query"), "query", required=True, max_len=1000) or ""
        anio = _sanitize_int(args.get("anio"), "anio", min_val=1900, max_val=2100)
        q_tokens = _tokenize(query)

        meta = self._read_json("index/metadata-completo.json")
        docs = meta.get("documentos", []) if isinstance(meta, dict) else []
        resultados = []
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            emisor = str(doc.get("organismo_emisor", "")).lower()
            tipo = str(doc.get("tipo", "")).lower()
            if "sii" not in emisor and tipo not in {"circular", "oficio", "resolucion"}:
                continue
            if anio is not None and doc.get("año_vigencia") != int(anio):
                continue
            haystack = " ".join(
                [
                    str(doc.get("nombre", "")),
                    str(doc.get("version_normativa", "")),
                    str(doc.get("id", "")),
                ]
            )
            score = len(q_tokens & _tokenize(haystack))
            if score > 0 or not q_tokens:
                resultados.append(
                    {
                        "id": doc.get("id"),
                        "nombre": doc.get("nombre"),
                        "tipo": doc.get("tipo"),
                        "año_vigencia": doc.get("año_vigencia"),
                        "estado": doc.get("estado"),
                        "url_oficial": doc.get("fuente_oficial_url"),
                        "path": doc.get("vigente_md"),
                        "score": score,
                    }
                )
        resultados.sort(key=lambda x: x["score"], reverse=True)
        return {
            "query": query,
            "anio": anio,
            "total": len(resultados),
            "resultados": resultados,
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_buscar_jurisprudencia(self, args: dict[str, Any]) -> dict[str, Any]:
        query = _sanitize_str(args.get("query"), "query", required=True, max_len=1000) or ""
        materia = _sanitize_str(
            args.get("materia"), "materia", max_len=64, pattern=_TRIBUTO_RE
        )
        q_tokens = _tokenize(query)

        cross_refs = self._read_json("index/cross-references.json")
        resultados = []
        for key, entry in (cross_refs.items() if isinstance(cross_refs, dict) else []):
            if not isinstance(entry, dict):
                continue
            tributos = [str(t).lower() for t in entry.get("tributos", [])]
            if materia and str(materia).lower() not in tributos:
                continue
            haystack = " ".join(
                [
                    str(entry.get("norma", "")),
                    str(entry.get("titulo", "")),
                    str(entry.get("descripcion", "")),
                    " ".join(tributos),
                ]
            )
            score = len(q_tokens & _tokenize(haystack))
            if score > 0:
                resultados.append(
                    {
                        "ref_key": key,
                        "norma_id": entry.get("id_documento"),
                        "articulo": entry.get("numero_articulo"),
                        "norma": entry.get("norma"),
                        "titulo": entry.get("titulo"),
                        "descripcion": entry.get("descripcion"),
                        "path": entry.get("path"),
                        "score": score,
                    }
                )
        resultados.sort(key=lambda x: x["score"], reverse=True)
        return {
            "query": query,
            "materia": materia,
            "total": len(resultados[:10]),
            "resultados": resultados[:10],
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_calcular_impuesto(self, args: dict[str, Any]) -> dict[str, Any]:
        tipo = (_sanitize_str(args.get("tipo_impuesto"), "tipo_impuesto", required=True, max_len=64) or "").lower()
        monto = _sanitize_float(args.get("monto_clp"), "monto_clp", default=0.0, min_val=0.0) or 0.0
        anio = _sanitize_int(
            args.get("anio_comercial"),
            "anio_comercial",
            default=self.settings.default_anio_comercial,
            min_val=1900,
            max_val=2100,
        ) or self.settings.default_anio_comercial
        utm = _sanitize_float(
            args.get("utm_clp"),
            "utm_clp",
            default=self.settings.operational.default_valor_utm,
            min_val=1.0,
        ) or self.settings.operational.default_valor_utm

        impuesto: int | None = None
        tasa: float | None = None
        base_legal: dict[str, str] | None = None

        if tipo == "iva":
            delegated = _invoke_rule(
                "rules.iva.calculadora_iva",
                ("calcular_iva_mensual",),
                {"debito_fiscal": round(monto * 0.19), "credito_fiscal": 0.0, "valor_utm": utm},
            )
            if isinstance(delegated, dict):
                res = delegated.get("resultado", {})
                raw_imp = res.get("iva_a_pagar_clp") if isinstance(res, dict) else None
                if raw_imp is not None:
                    impuesto = round(float(raw_imp))
                tasa = 0.19
            if impuesto is None:
                tasa = 0.19
                impuesto = round(monto * tasa)
            base_legal = {"norma_id": "dl-825-ley-impuesto-ventas-servicios", "articulo": "14"}
        elif tipo in {"idpc_general", "idpc_propyme", "impuesto_adicional", "ppm", "igc", "segunda_categoria"}:
            fn_map = {
                "idpc_general": ("calcular_idpc",),
                "idpc_propyme": ("calcular_idpc",),
                "impuesto_adicional": (),
                "ppm": ("calcular_ppm_obligatorio",),
                "igc": (),
                "segunda_categoria": (),
            }
            delegated = _invoke_rule(
                "rules.renta.calculadora_renta",
                fn_map[tipo],
                {
                    "renta_liquida_imponible": monto,
                    "ingresos_brutos": monto,
                    "regimen": "14D3" if tipo == "idpc_propyme" else "14A",
                    "anio_comercial": anio,
                },
            )
            if isinstance(delegated, dict):
                raw_imp = (
                    delegated.get("impuesto_determinado_clp")
                    or delegated.get("impuesto")
                    or delegated.get("idpc")
                    or delegated.get("ppm")
                )
                if raw_imp is not None:
                    impuesto = round(float(raw_imp))
                if delegated.get("tasa_nominal") is not None or delegated.get("tasa") is not None:
                    tasa = float(delegated.get("tasa_nominal") or delegated.get("tasa"))
            elif isinstance(delegated, (int, float)):
                impuesto = round(float(delegated))

            if tipo == "idpc_general":
                tasa = tasa if tasa is not None else 0.27
                impuesto = impuesto if impuesto is not None else round(monto * tasa)
                base_legal = {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "20"}
            elif tipo == "idpc_propyme":
                default_tasa, base_legal = self._resolve_propyme_rate(anio)
                tasa = tasa if tasa is not None else default_tasa
                impuesto = impuesto if impuesto is not None else round(monto * tasa)
            elif tipo == "impuesto_adicional":
                tasa = tasa if tasa is not None else 0.35
                impuesto = impuesto if impuesto is not None else round(monto * tasa)
                base_legal = {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14"}
            elif tipo == "ppm":
                tasa = tasa if tasa is not None else 0.01
                impuesto = impuesto if impuesto is not None else round(monto * tasa)
                base_legal = {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "84"}
            else:
                if impuesto is None or tasa is None:
                    unidad = utm * 12 if tipo == "igc" else utm
                    tramos = [
                        (13.5, 0.0, 0.0),
                        (30.0, 0.04, 0.54),
                        (50.0, 0.08, 1.74),
                        (70.0, 0.135, 4.49),
                        (90.0, 0.23, 11.14),
                        (120.0, 0.304, 17.80),
                        (310.0, 0.35, 23.32),
                        (float("inf"), 0.40, 38.82),
                    ]
                    monto_unidades = monto / unidad if unidad > 0 else 0.0
                    tasa = 0.0
                    rebaja_u = 0.0
                    for limite, rate, rebaja in tramos:
                        if monto_unidades <= limite:
                            tasa = rate
                            rebaja_u = rebaja
                            break
                    impuesto = max(0, round((monto_unidades * tasa - rebaja_u) * unidad))
                art = "42" if tipo == "segunda_categoria" else "14"
                base_legal = {"norma_id": "dl-824-ley-impuesto-renta", "articulo": art}
        else:
            return {
                "error": f"Tipo de impuesto no soportado: '{tipo}'.",
                "tipos_soportados": [
                    "iva",
                    "idpc_general",
                    "idpc_propyme",
                    "igc",
                    "segunda_categoria",
                    "impuesto_adicional",
                    "ppm",
                ],
                "disclaimer": MANDATORY_DISCLAIMER,
            }

        return {
            "tipo_impuesto": tipo,
            "anio_comercial": anio,
            "base_imponible_clp": round(monto),
            "tasa_nominal": tasa,
            "impuesto_determinado_clp": impuesto,
            "tasa_efectiva": round(impuesto / monto, 6) if monto > 0 else 0.0,
            "base_legal": base_legal,
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_comparar_regimenes(self, args: dict[str, Any]) -> dict[str, Any]:
        utilidad = _sanitize_float(args.get("utilidad_clp"), "utilidad_clp", default=0.0, min_val=0.0) or 0.0
        ingresos_uf = _sanitize_float(
            args.get("ingresos_anuales_uf"), "ingresos_anuales_uf", default=25000.0, min_val=0.0
        ) or 25000.0
        retiros = _sanitize_float(args.get("retiros_clp"), "retiros_clp", default=0.0, min_val=0.0) or 0.0
        anio = _sanitize_int(
            args.get("anio_comercial"),
            "anio_comercial",
            default=self.settings.default_anio_comercial,
            min_val=1900,
            max_val=2100,
        ) or self.settings.default_anio_comercial

        delegated = _invoke_rule(
            "rules.renta.calculadora_renta",
            ("comparar_regimenes",),
            {
                "ingresos_anuales_uf": ingresos_uf,
                "utilidad_tributaria": utilidad,
                "anio_comercial": anio,
            },
        )
        if isinstance(delegated, dict) and "comparacion" in delegated:
            _, propyme_cita = self._resolve_propyme_rate(anio)
            delegated.setdefault(
                "citas",
                [
                    {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14"},
                    propyme_cita,
                ],
            )
            delegated.setdefault("disclaimer", MANDATORY_DISCLAIMER)
            return delegated

        elegible_propyme = ingresos_uf <= 75000.0
        tasa_propyme, propyme_cita = self._resolve_propyme_rate(anio)

        regimen_14a = {
            "regimen": "Art. 14 letra A LIR (Semi-Integrado)",
            "elegible": True,
            "tasa_idpc": 0.27,
            "idpc_empresa_clp": round(utilidad * 0.27),
            "credito_propietarios_pct": 0.65,
            "credito_disponible_clp": round(min(retiros, utilidad) * 0.27 * 0.65),
        }
        regimen_14d3 = {
            "regimen": "Art. 14 letra D N° 3 LIR (Pro Pyme General)",
            "elegible": elegible_propyme,
            "tasa_idpc": tasa_propyme,
            "idpc_empresa_clp": round(utilidad * tasa_propyme) if elegible_propyme else None,
            "credito_propietarios_pct": 1.0,
            "credito_disponible_clp": (
                round(min(retiros, utilidad) * tasa_propyme) if elegible_propyme else None
            ),
        }
        regimen_14d8 = {
            "regimen": "Art. 14 letra D N° 8 LIR (Pro Pyme Transparente)",
            "elegible": elegible_propyme,
            "tasa_idpc": 0.0,
            "idpc_empresa_clp": 0 if elegible_propyme else None,
            "base_imponible_propietarios_clp": round(utilidad) if elegible_propyme else None,
        }

        return {
            "anio_comercial": anio,
            "ingresos_anuales_uf": ingresos_uf,
            "utilidad_clp": round(utilidad),
            "retiros_clp": round(retiros),
            "comparacion": [regimen_14a, regimen_14d3, regimen_14d8],
            "citas": [
                {"norma_id": "dl-824-ley-impuesto-renta", "articulo": "14"},
                propyme_cita,
            ],
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_analizar_cumplimiento(self, args: dict[str, Any]) -> dict[str, Any]:
        escenario = _sanitize_str(args.get("escenario"), "escenario", required=True, max_len=4000) or ""
        fecha = _sanitize_str(
            args.get("fecha_aplicacion"),
            "fecha_aplicacion",
            max_len=32,
            default=self.settings.today_iso(),
        ) or self.settings.today_iso()
        validate_iso_date(fecha, "fecha_aplicacion")

        respuesta = self.coordinator.responder_consulta(
            query=escenario,
            fecha_aplicacion=fecha,
        )
        relaciones_grafo: list[Any] = []
        if self.graph is not None and not respuesta["abstencion_requerida"]:
            for method_name in ("get_related", "vecinos", "related_nodes"):
                method = getattr(self.graph, method_name, None)
                if callable(method) and respuesta["citas"]:
                    first_cita = respuesta["citas"][0]
                    node_id = first_cita.get("ref_key") or first_cita.get("norma_id")
                    try:
                        relaciones_grafo = list(method(node_id))
                    except Exception:
                        relaciones_grafo = []
                    break

        respuesta["relaciones_grafo"] = relaciones_grafo
        return respuesta

    def _tool_verificar_cita(self, args: dict[str, Any]) -> dict[str, Any]:
        norma_id = _sanitize_str(
            args.get("norma_id"), "norma_id", required=True, max_len=128, pattern=_NORMA_ID_RE
        ) or ""
        articulo = _sanitize_str(
            args.get("articulo"), "articulo", required=True, max_len=64, pattern=_ARTICULO_RE
        ) or ""
        fecha = _sanitize_str(args.get("fecha_aplicacion"), "fecha_aplicacion", max_len=32)
        if fecha is not None:
            validate_iso_date(fecha, "fecha_aplicacion")
        res = self.verifier.verificar_cita(
            norma_id=norma_id,
            articulo=articulo,
            fecha_aplicacion=str(fecha) if fecha else None,
        )
        res["disclaimer"] = MANDATORY_DISCLAIMER
        return res

    def _tool_obtener_calendario(self, args: dict[str, Any]) -> dict[str, Any]:
        anio = _sanitize_int(
            args.get("anio"),
            "anio",
            default=self.settings.current_year,
            min_val=1900,
            max_val=2100,
        ) or self.settings.current_year
        mes = _sanitize_int(args.get("mes"), "mes", min_val=1, max_val=12)

        obligaciones = [
            {
                "formulario": "F29",
                "descripcion": "Declaración Mensual y Pago Simultáneo de IVA y PPM",
                "periodicidad": "mensual",
                "dia_vencimiento": "12 (o 20 para facturadores electrónicos)",
                "mes": int(mes) if mes else "todos",
                "anio": anio,
            },
            {
                "formulario": "F50",
                "descripcion": "Declaración Mensual y Pago Simultáneo de Impuesto Adicional y otros",
                "periodicidad": "mensual",
                "dia_vencimiento": "12",
                "mes": int(mes) if mes else "todos",
                "anio": anio,
            },
            {
                "formulario": "F22",
                "descripcion": "Declaración Anual de Impuesto a la Renta (Operación Renta)",
                "periodicidad": "anual",
                "dia_vencimiento": "30 de abril",
                "mes": 4,
                "anio": anio,
            },
        ]
        if mes is not None:
            m_int = int(mes)
            obligaciones = [
                ob for ob in obligaciones if ob["mes"] == "todos" or ob["mes"] == m_int
            ]

        vigencias_candidate = (
            self.settings.paths.proximas_vigencias_file
            if anio >= self.settings.current_year
            else self.settings.paths.monitoring_dir / f"vigencias-{anio}.md"
        )
        vigencias_file = self._resolve_safe_path(vigencias_candidate)
        vigencias_extracto = (
            vigencias_file.read_text(encoding="utf-8")[:1500]
            if vigencias_file.exists()
            else ""
        )

        return {
            "anio": anio,
            "mes": mes,
            "obligaciones": obligaciones,
            "vigencias_referencia": vigencias_extracto,
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    def _tool_detectar_cambios(self, args: dict[str, Any]) -> dict[str, Any]:
        desde = _sanitize_str(args.get("desde"), "desde", max_len=32)
        if desde is not None:
            validate_iso_date(desde, "desde")
        hashes = self._read_json("index/hashes.json")
        meta = self._read_json("index/metadata-completo.json")
        docs = meta.get("documentos", []) if isinstance(meta, dict) else []

        cambios_registrados = []
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            fecha_rev = str(doc.get("fecha_ultima_revision", ""))
            if desde and fecha_rev and fecha_rev < str(desde):
                continue
            cambios_registrados.append(
                {
                    "id": doc.get("id"),
                    "nombre": doc.get("nombre"),
                    "estado": doc.get("estado"),
                    "fecha_ultima_revision": fecha_rev,
                    "hash_sha256": doc.get("hash_sha256"),
                }
            )

        proximas_path = self._resolve_safe_path(self.settings.paths.proximas_vigencias_file)
        proximas = proximas_path.read_text(encoding="utf-8") if proximas_path.exists() else ""

        return {
            "desde": desde,
            "total_documentos_monitoreados": len(cambios_registrados),
            "documentos": cambios_registrados,
            "hashes_registrados": len(hashes) if isinstance(hashes, dict) else 0,
            "vigencias_proximas": proximas[:1500],
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    # ------------------------------------------------------------------
    # Interfaz MCP & JSON-RPC 2.0
    # ------------------------------------------------------------------

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Ejecuta una herramienta MCP registrada y retorna el formato estándar MCP."""
        t0 = time.perf_counter()
        if self._closed:
            err_payload = {
                "error": "Servidor MCP cerrado por estado no recuperable.",
                "error_code": -32000,
            }
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }

        handler = self._handlers.get(name)
        if handler is None:
            err_payload = {"error": f"Herramienta desconocida: '{name}'.", "error_code": -32601}
            self.logger.warning(
                "tool_call_unknown",
                extra={"tool": name, "status": "error", "error_code": -32601},
            )
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }

        if arguments is not None and not isinstance(arguments, dict):
            err_payload = {
                "error": "Los argumentos deben ser un diccionario.",
                "error_code": -32602,
            }
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }

        try:
            self._check_rate_limit(session_id)
            result = handler(arguments or {})
            is_error = bool(result.get("error"))
            duration_ms = round((time.perf_counter() - t0) * 1000, 3)
            self.logger.info(
                "tool_call_completed",
                extra={
                    "tool": name,
                    "status": "error" if is_error else "ok",
                    "duration_ms": duration_ms,
                },
            )
            return {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result,
                "isError": is_error,
            }
        except CorpusInconsistenteError as exc:
            self.close("corpus_inconsistente")
            err_payload = {
                "error": "Error de estado del corpus no recuperable. Servidor cerrado.",
                "error_code": -32000,
                "error_type": type(exc).__name__,
            }
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }
        except TributariaChileError as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000, 3)
            err_payload = {
                "error": exc.message,
                "error_code": exc.jsonrpc_code,
                "error_type": type(exc).__name__,
            }
            self.logger.warning(
                "tool_call_domain_error",
                extra={
                    "tool": name,
                    "status": "error",
                    "error_code": exc.jsonrpc_code,
                    "error_type": type(exc).__name__,
                    "duration_ms": duration_ms,
                },
            )
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000, 3)
            err_payload = {"error": f"Error interno ejecutando '{name}'.", "error_code": -32603}
            self.logger.error(
                "tool_call_internal_error",
                extra={
                    "tool": name,
                    "status": "error",
                    "error_code": -32603,
                    "error_type": type(exc).__name__,
                    "duration_ms": duration_ms,
                },
            )
            return {
                "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False)}],
                "structuredContent": err_payload,
                "isError": True,
            }

    def handle_jsonrpc(
        self,
        request: dict[str, Any],
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Procesa un mensaje JSON-RPC 2.0 (initialize, tools/list, tools/call)."""
        req_id = request.get("id") if isinstance(request, dict) else None
        if self._closed:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32000,
                    "message": "Server closed due to unrecoverable state error",
                },
            }
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid Request"},
            }

        try:
            self._check_rate_limit(session_id)
        except RateLimitExceededError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": exc.to_jsonrpc_error(),
            }

        method = request.get("method")
        params = request.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": self.SERVER_NAME,
                        "version": self.SERVER_VERSION,
                    },
                },
            }

        if method in {"notifications/initialized", "ping"}:
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_tools()},
            }

        if method == "tools/call":
            if not isinstance(params, dict) or not params.get("name"):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params: 'name' is required"},
                }
            tool_name = str(params["name"])
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params: 'arguments' must be dict"},
                }
            if tool_name not in self._handlers:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": f"Unknown tool: {tool_name}"},
                }
            try:
                handler = self._handlers[tool_name]
                t0 = time.perf_counter()
                result = handler(arguments)
                is_error = bool(result.get("error"))
                duration_ms = round((time.perf_counter() - t0) * 1000, 3)
                self.logger.info(
                    "jsonrpc_tool_call",
                    extra={
                        "method": method,
                        "tool": tool_name,
                        "request_id": req_id,
                        "status": "error" if is_error else "ok",
                        "duration_ms": duration_ms,
                    },
                )
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                        "structuredContent": result,
                        "isError": is_error,
                    },
                }
            except CorpusInconsistenteError:
                self.close("corpus_inconsistente")
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32000,
                        "message": "Server closed due to unrecoverable state error",
                    },
                }
            except TributariaChileError as exc:
                self.logger.warning(
                    "jsonrpc_domain_error",
                    extra={
                        "method": method,
                        "tool": tool_name,
                        "request_id": req_id,
                        "status": "error",
                        "error_code": exc.jsonrpc_code,
                        "error_type": type(exc).__name__,
                    },
                )
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": exc.to_jsonrpc_error(),
                }
            except Exception as exc:
                self.close(type(exc).__name__)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32000,
                        "message": "Server closed due to unrecoverable internal error",
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
