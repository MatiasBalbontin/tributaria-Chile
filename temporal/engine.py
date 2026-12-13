"""Motor temporal para resolución de vigencias normativas y tasas tributarias."""

from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional, Union

from utils.exceptions import (
    CorpusInconsistenteError,
    ParametroInvalidoError,
    PeriodoSinTasaError,
    RegimenInvalidoError,
    validate_iso_date,
)

if TYPE_CHECKING:
    from config.settings import Settings

_REGIMEN_ALIASES = {
    "14A": "14A",
    "14-A": "14A",
    "14 A": "14A",
    "14D3": "14D3",
    "14-D-3": "14D3",
    "14 D 3": "14D3",
    "14D8": "14D8",
    "14-D-8": "14D8",
    "14 D 8": "14D8",
    "IVA": "IVA",
    "IA": "IA",
    "PPM": "PPM",
}


class TemporalEngine:
    """Resuelve vigencias históricas de normas y tasas IDPC por año comercial."""

    def __init__(
        self,
        base_dir: Optional[Union[str, Path]] = None,
        vigencias_path: Optional[Union[str, Path]] = None,
        tasas_path: Optional[Union[str, Path]] = None,
        hashes_path: Optional[Union[str, Path]] = None,
        settings: Optional["Settings"] = None,
        use_cache: bool = True,
        stat_check_interval: float = 0.05,
    ) -> None:
        if settings is not None:
            self.settings = settings
            self.base_dir = Path(base_dir).resolve() if base_dir is not None else settings.paths.repo_root
            self.vigencias_path = (
                Path(vigencias_path).resolve()
                if vigencias_path is not None
                else settings.paths.vigencias_file
            )
            self.tasas_path = (
                Path(tasas_path).resolve()
                if tasas_path is not None
                else settings.paths.tasas_idpc_file
            )
            self.hashes_path = (
                Path(hashes_path).resolve()
                if hashes_path is not None
                else settings.paths.hashes_file
            )
        else:
            from config.settings import get_settings

            resolved_base = (
                Path(base_dir).resolve()
                if base_dir is not None
                else Path(__file__).resolve().parent.parent
            )
            self.settings = get_settings(repo_root=resolved_base)
            self.base_dir = resolved_base
            self.vigencias_path = (
                Path(vigencias_path).resolve()
                if vigencias_path is not None
                else self.settings.paths.vigencias_file
            )
            self.tasas_path = (
                Path(tasas_path).resolve()
                if tasas_path is not None
                else self.settings.paths.tasas_idpc_file
            )
            self.hashes_path = (
                Path(hashes_path).resolve()
                if hashes_path is not None
                else self.settings.paths.hashes_file
            )

        self._use_cache = use_cache
        self._cache_ttl = self.settings.operational.cache_ttl_seconds
        self._stat_check_interval = max(0.0, float(stat_check_interval))
        self._cache_lock = threading.RLock()
        self._json_cache: dict[Path, tuple[tuple[int, int, int, int], str, float, dict[str, Any]]] = {}
        self._result_cache: dict[tuple[Any, ...], tuple[str, dict[str, Any]]] = {}

    def invalidate_cache(self) -> None:
        """Limpia explícitamente la caché en memoria de JSON y resultados."""
        with self._cache_lock:
            self._json_cache.clear()
            self._result_cache.clear()

    @staticmethod
    def _sha256_file(path: Path) -> str:
        if not path.exists():
            return "missing"
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    def _stat_signature(self, path: Path) -> tuple[int, int, int, int]:
        try:
            st_file = path.stat()
        except FileNotFoundError as exc:
            raise CorpusInconsistenteError(f"Archivo normativo/temporal no encontrado: {path}") from exc
        try:
            st_hashes = self.hashes_path.stat()
            return (st_file.st_mtime_ns, st_file.st_size, st_hashes.st_mtime_ns, st_hashes.st_size)
        except FileNotFoundError:
            return (st_file.st_mtime_ns, st_file.st_size, 0, 0)

    def _load_json_raw(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise CorpusInconsistenteError(f"Archivo normativo/temporal no encontrado: {path}")
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise CorpusInconsistenteError(f"JSON inválido en {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise CorpusInconsistenteError(f"Estructura JSON inválida en {path}: se esperaba objeto.")
        return data

    def _load_json_cached(self, path: Path) -> tuple[str, dict[str, Any]]:
        """Carga JSON con caché thread-safe invalidada por TTL, stat y SHA-256 + index/hashes.json."""
        if not self._use_cache:
            return "nocache", self._load_json_raw(path)

        now = time.monotonic()
        with self._cache_lock:
            cached = self._json_cache.get(path)
            if cached is not None:
                c_sig, c_token, c_ts, c_data = cached
                if self._stat_check_interval > 0 and (now - c_ts) <= self._stat_check_interval:
                    return c_token, c_data

        sig = self._stat_signature(path)
        with self._cache_lock:
            cached = self._json_cache.get(path)
            if cached is not None:
                c_sig, c_token, c_ts, c_data = cached
                if c_sig == sig and (self._cache_ttl == 0 or (now - c_ts) <= self._cache_ttl):
                    self._json_cache[path] = (c_sig, c_token, now, c_data)
                    return c_token, c_data

            token = f"{self._sha256_file(path)}:{self._sha256_file(self.hashes_path)}"
            if cached is not None and cached[1] == token:
                # Archivo y hashes.json tienen idéntico SHA-256; refresca timestamp
                self._json_cache[path] = (sig, token, now, cached[3])
                return token, cached[3]

            data = self._load_json_raw(path)
            self._json_cache[path] = (sig, token, now, data)
            # Limpia caché de resultados si cambió el token
            if cached is not None and cached[1] != token:
                self._result_cache.clear()
            return token, data

    def _load_json(self, path: Path) -> dict[str, Any]:
        _, data = self._load_json_cached(path)
        return data

    @staticmethod
    def _normalize_regimen(regimen: str) -> str:
        key = " ".join(regimen.strip().upper().split())
        return _REGIMEN_ALIASES.get(key, key)

    def consultar_vigencia(self, norma_id: str, fecha_aplicacion: str) -> dict[str, Any]:
        """Resuelve la versión vigente de `norma_id` en la fecha ISO `fecha_aplicacion`."""
        if not isinstance(norma_id, str) or not norma_id.strip():
            raise ParametroInvalidoError("norma_id debe ser un string no vacío.")
        fecha_dt = validate_iso_date(fecha_aplicacion, "fecha_aplicacion")
        token, registro = self._load_json_cached(self.vigencias_path)
        cache_key = ("vigencia", norma_id, fecha_aplicacion)
        if self._use_cache:
            with self._cache_lock:
                cached_res = self._result_cache.get(cache_key)
                if cached_res is not None and cached_res[0] == token:
                    return dict(cached_res[1])

        normas = registro.get("normas", {})
        norma = normas.get(norma_id)

        if norma is None:
            result: dict[str, Any] = {
                "norma_id": norma_id,
                "titulo": None,
                "fecha_aplicacion": fecha_aplicacion,
                "encontrado": False,
                "vigente": False,
                "es_version_actual": False,
                "version_id": None,
                "version": None,
                "vigencia_desde": None,
                "vigencia_hasta": None,
                "norma_modificatoria": None,
                "disposiciones_transitorias": None,
            }
            if self._use_cache:
                with self._cache_lock:
                    self._result_cache[cache_key] = (token, result)
            return dict(result)

        for version in norma.get("versiones", []):
            desde = date.fromisoformat(version["vigencia_desde"])
            hasta_raw = version.get("vigencia_hasta")
            hasta = date.fromisoformat(hasta_raw) if hasta_raw is not None else None

            if desde <= fecha_dt and (hasta is None or fecha_dt <= hasta):
                result = {
                    "norma_id": norma_id,
                    "titulo": norma.get("titulo"),
                    "fecha_aplicacion": fecha_aplicacion,
                    "encontrado": True,
                    "vigente": True,
                    "es_version_actual": hasta is None,
                    "version_id": version.get("version_id"),
                    "version": version,
                    "vigencia_desde": version.get("vigencia_desde"),
                    "vigencia_hasta": hasta_raw,
                    "norma_modificatoria": version.get("norma_modificatoria"),
                    "disposiciones_transitorias": version.get(
                        "disposiciones_transitorias"
                    ),
                }
                if self._use_cache:
                    with self._cache_lock:
                        self._result_cache[cache_key] = (token, result)
                return dict(result)

        result = {
            "norma_id": norma_id,
            "titulo": norma.get("titulo"),
            "fecha_aplicacion": fecha_aplicacion,
            "encontrado": True,
            "vigente": False,
            "es_version_actual": False,
            "version_id": None,
            "version": None,
            "vigencia_desde": None,
            "vigencia_hasta": None,
            "norma_modificatoria": None,
            "disposiciones_transitorias": None,
        }
        if self._use_cache:
            with self._cache_lock:
                self._result_cache[cache_key] = (token, result)
        return dict(result)

    def obtener_tasa_idpc(self, regimen: str, anio_comercial: int) -> dict[str, Any]:
        """Obtiene la tasa, base legal y condiciones transitorias para un régimen y año comercial."""
        if not isinstance(anio_comercial, int) or isinstance(anio_comercial, bool):
            raise ParametroInvalidoError("anio_comercial debe ser un entero.")

        codigo = self._normalize_regimen(regimen)
        token, data = self._load_json_cached(self.tasas_path)
        cache_key = ("tasa", codigo, anio_comercial)
        if self._use_cache:
            with self._cache_lock:
                cached_res = self._result_cache.get(cache_key)
                if cached_res is not None and cached_res[0] == token:
                    return dict(cached_res[1])

        regimenes = data.get("regimenes", {})
        reg_data = regimenes.get(codigo)

        if reg_data is None:
            raise RegimenInvalidoError(f"Régimen tributario no parametrizado: {regimen}")

        for periodo in reg_data.get("periodos", []):
            desde = periodo["anio_comercial_desde"]
            hasta = periodo.get("anio_comercial_hasta")
            if desde <= anio_comercial and (hasta is None or anio_comercial <= hasta):
                tasa = float(periodo["tasa"])
                result = {
                    "regimen": codigo,
                    "nombre": reg_data.get("nombre"),
                    "impuesto": reg_data.get("impuesto"),
                    "anio_comercial": anio_comercial,
                    "anio_tributario": anio_comercial + 1,
                    "tasa": tasa,
                    "tasa_porcentaje": f"{round(tasa * 100, 4):g}%",
                    "es_transitoria": bool(periodo["es_transitoria"]),
                    "base_legal": periodo["base_legal"],
                    "condiciones_transitorias": periodo["condiciones_transitorias"],
                    "vigencia_desde_anio": desde,
                    "vigencia_hasta_anio": hasta,
                }
                if self._use_cache:
                    with self._cache_lock:
                        self._result_cache[cache_key] = (token, result)
                return dict(result)

        raise PeriodoSinTasaError(
            f"No existe tasa parametrizada para el régimen '{codigo}' en el año comercial {anio_comercial}."
        )
