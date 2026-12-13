"""Motor temporal para resolución de vigencias normativas y tasas tributarias."""

from __future__ import annotations

import json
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

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any]:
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

    @staticmethod
    def _normalize_regimen(regimen: str) -> str:
        key = " ".join(regimen.strip().upper().split())
        return _REGIMEN_ALIASES.get(key, key)

    def consultar_vigencia(self, norma_id: str, fecha_aplicacion: str) -> dict[str, Any]:
        """Resuelve la versión vigente de `norma_id` en la fecha ISO `fecha_aplicacion`."""
        if not isinstance(norma_id, str) or not norma_id.strip():
            raise ParametroInvalidoError("norma_id debe ser un string no vacío.")
        fecha_dt = validate_iso_date(fecha_aplicacion, "fecha_aplicacion")
        registro = self._load_json(self.vigencias_path)
        normas = registro.get("normas", {})
        norma = normas.get(norma_id)

        if norma is None:
            return {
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

        for version in norma.get("versiones", []):
            desde = date.fromisoformat(version["vigencia_desde"])
            hasta_raw = version.get("vigencia_hasta")
            hasta = date.fromisoformat(hasta_raw) if hasta_raw is not None else None

            if desde <= fecha_dt and (hasta is None or fecha_dt <= hasta):
                return {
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

        return {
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

    def obtener_tasa_idpc(self, regimen: str, anio_comercial: int) -> dict[str, Any]:
        """Obtiene la tasa, base legal y condiciones transitorias para un régimen y año comercial."""
        if not isinstance(anio_comercial, int) or isinstance(anio_comercial, bool):
            raise ParametroInvalidoError("anio_comercial debe ser un entero.")

        codigo = self._normalize_regimen(regimen)
        data = self._load_json(self.tasas_path)
        regimenes = data.get("regimenes", {})
        reg_data = regimenes.get(codigo)

        if reg_data is None:
            raise RegimenInvalidoError(f"Régimen tributario no parametrizado: {regimen}")

        for periodo in reg_data.get("periodos", []):
            desde = periodo["anio_comercial_desde"]
            hasta = periodo.get("anio_comercial_hasta")
            if desde <= anio_comercial and (hasta is None or anio_comercial <= hasta):
                tasa = float(periodo["tasa"])
                return {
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

        raise PeriodoSinTasaError(
            f"No existe tasa parametrizada para el régimen '{codigo}' en el año comercial {anio_comercial}."
        )
