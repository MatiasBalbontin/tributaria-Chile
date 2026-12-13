"""Fuente única de configuración centralizada para tributaria-Chile."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional, Union

import yaml

_DEFAULT_REPO_ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(base: Path, raw: Union[str, Path]) -> Path:
    candidate = Path(raw)
    return candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()


@dataclass(frozen=True)
class CorpusPaths:
    """Rutas del corpus normativo, índices, tasas y monitoreo."""

    repo_root: Path
    normativa_dir: Path
    index_dir: Path
    data_dir: Path
    monitoring_dir: Path
    rules_dir: Path
    schemas_dir: Path
    sources_dir: Path
    temporal_dir: Path
    vigencias_file: Path
    tasas_idpc_file: Path
    hashes_file: Path
    metadata_file: Path
    por_tributo_file: Path
    cross_references_file: Path
    proximas_vigencias_file: Path

    def __post_init__(self) -> None:
        for field_name in (
            "repo_root",
            "normativa_dir",
            "index_dir",
            "data_dir",
            "monitoring_dir",
            "rules_dir",
            "schemas_dir",
            "sources_dir",
            "temporal_dir",
            "vigencias_file",
            "tasas_idpc_file",
            "hashes_file",
            "metadata_file",
            "por_tributo_file",
            "cross_references_file",
            "proximas_vigencias_file",
        ):
            val = getattr(self, field_name)
            if not isinstance(val, Path):
                raise TypeError(f"{field_name} debe ser pathlib.Path, recibido {type(val).__name__}")

    @classmethod
    def from_root(
        cls,
        repo_root: Union[str, Path],
        overrides: Optional[dict[str, Any]] = None,
    ) -> "CorpusPaths":
        root = Path(repo_root).resolve()
        ov = overrides or {}
        normativa_dir = _resolve_path(root, ov.get("normativa_dir", "normativa"))
        index_dir = _resolve_path(root, ov.get("index_dir", "index"))
        data_dir = _resolve_path(root, ov.get("data_dir", "data"))
        monitoring_dir = _resolve_path(root, ov.get("monitoring_dir", "monitoring"))
        rules_dir = _resolve_path(root, ov.get("rules_dir", "rules"))
        schemas_dir = _resolve_path(root, ov.get("schemas_dir", "schemas"))
        sources_dir = _resolve_path(root, ov.get("sources_dir", "_sources"))
        temporal_dir = _resolve_path(root, ov.get("temporal_dir", "temporal"))

        # Resuelve el archivo de vigencias futuras sin hardcodear años si existe otro patrón
        default_proximas = monitoring_dir / "vigencias-proximas-2026-2027.md"
        if "proximas_vigencias_file" in ov:
            proximas_file = _resolve_path(root, ov["proximas_vigencias_file"])
        elif default_proximas.exists():
            proximas_file = default_proximas
        else:
            candidates = sorted(monitoring_dir.glob("vigencias-proximas-*.md"))
            proximas_file = candidates[-1] if candidates else default_proximas

        return cls(
            repo_root=root,
            normativa_dir=normativa_dir,
            index_dir=index_dir,
            data_dir=data_dir,
            monitoring_dir=monitoring_dir,
            rules_dir=rules_dir,
            schemas_dir=schemas_dir,
            sources_dir=sources_dir,
            temporal_dir=temporal_dir,
            vigencias_file=_resolve_path(
                root, ov.get("vigencias_file", temporal_dir / "vigencias" / "registro-vigencias.json")
            ),
            tasas_idpc_file=_resolve_path(
                root, ov.get("tasas_idpc_file", data_dir / "tasas" / "tasas-idpc-pro-pyme.json")
            ),
            hashes_file=_resolve_path(root, ov.get("hashes_file", index_dir / "hashes.json")),
            metadata_file=_resolve_path(
                root, ov.get("metadata_file", index_dir / "metadata-completo.json")
            ),
            por_tributo_file=_resolve_path(
                root, ov.get("por_tributo_file", index_dir / "por-tributo.json")
            ),
            cross_references_file=_resolve_path(
                root, ov.get("cross_references_file", index_dir / "cross-references.json")
            ),
            proximas_vigencias_file=proximas_file,
        )

    def allowed_mcp_base_dirs(self) -> tuple[Path, ...]:
        """Directorios base permitidos para lectura de archivos en el servidor MCP."""
        return (
            self.normativa_dir,
            self.index_dir,
            self.data_dir,
            self.monitoring_dir,
            self.rules_dir,
        )


@dataclass(frozen=True)
class OperationalSettings:
    """Parámetros operativos del sistema y del servidor MCP."""

    version: str = "3.1.0"
    mcp_server_name: str = "tributaria-chile-mcp"
    mcp_server_version: str = "0.3.0"
    mcp_protocol_version: str = "2024-11-05"
    default_valor_utm: float = 68000.0
    cache_ttl_seconds: float = 300.0
    rate_limit_max_requests: int = 120
    rate_limit_window_seconds: float = 60.0
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if not self.version or not isinstance(self.version, str):
            raise ValueError("version debe ser un string no vacío.")
        if self.default_valor_utm <= 0:
            raise ValueError("default_valor_utm debe ser > 0.")
        if self.cache_ttl_seconds < 0:
            raise ValueError("cache_ttl_seconds debe ser >= 0.")
        if self.rate_limit_max_requests <= 0:
            raise ValueError("rate_limit_max_requests debe ser > 0.")
        if self.rate_limit_window_seconds <= 0:
            raise ValueError("rate_limit_window_seconds debe ser > 0.")
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.log_level.upper() not in valid_levels:
            raise ValueError(f"log_level inválido: {self.log_level}")


@dataclass(frozen=True)
class Settings:
    """Configuración raíz inmutable de tributaria-Chile."""

    paths: CorpusPaths
    operational: OperationalSettings = field(default_factory=OperationalSettings)
    config_yaml_path: Optional[Path] = None

    @staticmethod
    def today() -> date:
        """Retorna la fecha actual del sistema."""
        return date.today()

    @staticmethod
    def today_iso() -> str:
        """Retorna la fecha actual del sistema en formato ISO YYYY-MM-DD."""
        return date.today().isoformat()

    @property
    def current_year(self) -> int:
        """Retorna el año calendario actual del sistema."""
        return date.today().year

    @property
    def default_anio_comercial(self) -> int:
        """Retorna el año comercial por defecto derivado del reloj del sistema."""
        return date.today().year

    @classmethod
    def from_repo_root(
        cls,
        repo_root: Optional[Union[str, Path]] = None,
        config_yaml: Optional[Union[str, Path]] = None,
        operational_overrides: Optional[dict[str, Any]] = None,
    ) -> "Settings":
        env_root = os.environ.get("TRIBUTARIA_CHILE_ROOT")
        resolved_root = (
            Path(repo_root).resolve()
            if repo_root is not None
            else (Path(env_root).resolve() if env_root else _DEFAULT_REPO_ROOT)
        )

        yaml_path = (
            Path(config_yaml).resolve()
            if config_yaml is not None
            else resolved_root / "scripts" / "config.yaml"
        )
        path_overrides: dict[str, Any] = {}
        loaded_yaml: Optional[Path] = None

        if yaml_path.exists():
            loaded_yaml = yaml_path
            with yaml_path.open("r", encoding="utf-8") as fh:
                raw_cfg = yaml.safe_load(fh) or {}
            if isinstance(raw_cfg, dict) and isinstance(raw_cfg.get("paths"), dict):
                path_overrides = dict(raw_cfg["paths"])

        paths = CorpusPaths.from_root(resolved_root, overrides=path_overrides)
        op_kwargs = dict(operational_overrides or {})
        if os.environ.get("TRIBUTARIA_LOG_LEVEL"):
            op_kwargs["log_level"] = os.environ["TRIBUTARIA_LOG_LEVEL"]
        operational = OperationalSettings(**op_kwargs)

        return cls(
            paths=paths,
            operational=operational,
            config_yaml_path=loaded_yaml,
        )


def get_settings(
    repo_root: Optional[Union[str, Path]] = None,
    config_yaml: Optional[Union[str, Path]] = None,
) -> Settings:
    """Construye y valida la configuración para el directorio raíz indicado."""
    return Settings.from_repo_root(repo_root=repo_root, config_yaml=config_yaml)
