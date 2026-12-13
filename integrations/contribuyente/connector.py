"""Conector aislado por RUT con mínimo privilegio, audit_log inmutable y control humano."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from utils.exceptions import ParametroInvalidoError

ALLOWED_DATASETS: frozenset[str] = frozenset({"RCV", "F29", "F22", "DDJJ", "DTE", "TGR"})
ALLOWED_SCOPES: frozenset[str] = frozenset({"read", "write", "submit"})


class HumanApprovalRequiredError(PermissionError):
    """Se lanza cuando se intenta ejecutar una operación sin aprobación humana explícita."""


def _parse_rut_parts(rut: str) -> tuple[str, str] | None:
    if not isinstance(rut, str):
        return None
    cleaned = rut.strip().replace(".", "").replace(" ", "").upper()
    if not cleaned:
        return None

    if "-" in cleaned:
        parts = cleaned.split("-")
        if len(parts) != 2:
            return None
        cuerpo, dv = parts
    else:
        if len(cleaned) < 2:
            return None
        cuerpo, dv = cleaned[:-1], cleaned[-1]

    if not cuerpo.isdigit() or int(cuerpo) <= 0:
        return None
    if len(dv) != 1 or dv not in "0123456789K":
        return None
    return cuerpo, dv


def validar_rut_chileno(rut: str) -> bool:
    """Valida un RUT chileno mediante el algoritmo Módulo 11."""
    parsed = _parse_rut_parts(rut)
    if parsed is None:
        return False

    cuerpo, dv = parsed
    suma = 0
    factor = 2
    for ch in reversed(cuerpo):
        suma += int(ch) * factor
        factor = 2 if factor == 7 else factor + 1

    resto = suma % 11
    calculado = 11 - resto
    if calculado == 11:
        dv_esperado = "0"
    elif calculado == 10:
        dv_esperado = "K"
    else:
        dv_esperado = str(calculado)

    return dv == dv_esperado


def normalizar_rut(rut: str) -> str:
    """Valida y normaliza un RUT chileno al formato canónico '12345678-K'."""
    if not validar_rut_chileno(rut):
        raise ParametroInvalidoError(f"RUT chileno inválido: '{rut}'")
    cuerpo, dv = _parse_rut_parts(rut)  # type: ignore[misc]
    return f"{int(cuerpo)}-{dv}"


class ContribuyenteSession:
    """Sesión aislada por RUT con resúmenes tributarios, scopes mínimos y audit_log inmutable."""

    def __init__(
        self,
        rut: str,
        scopes: Iterable[str] | None = None,
        workspace_root: str | Path | None = None,
    ) -> None:
        self.rut = normalizar_rut(rut)
        self.rut_raw = rut

        if scopes is None:
            self._scopes: frozenset[str] = frozenset({"read"})
        else:
            normalized_scopes: set[str] = set()
            for scope in scopes:
                s = str(scope).strip()
                if not s:
                    continue
                upper = s.upper()
                if upper in ALLOWED_DATASETS:
                    normalized_scopes.add(upper)
                elif ":" in s:
                    ds, act = s.split(":", 1)
                    ds_u, act_l = ds.strip().upper(), act.strip().lower()
                    if ds_u not in ALLOWED_DATASETS or act_l not in ALLOWED_SCOPES:
                        raise ParametroInvalidoError(f"Scope inválido: '{scope}'")
                    normalized_scopes.add(f"{ds_u}:{act_l}")
                elif s.lower() in ALLOWED_SCOPES:
                    normalized_scopes.add(s.lower())
                else:
                    raise ParametroInvalidoError(f"Scope inválido: '{scope}'")
            self._scopes = frozenset(normalized_scopes or {"read"})

        self._dataset_allowlist: frozenset[str] | None = self._extract_dataset_allowlist()

        self.workspace_dir: Path | None = None
        if workspace_root is not None:
            self.workspace_dir = Path(workspace_root).resolve() / self.rut
            self.workspace_dir.mkdir(parents=True, exist_ok=True)

        self._summaries: dict[str, dict[str, Any]] = {
            ds: {} for ds in sorted(ALLOWED_DATASETS)
        }
        self._audit_log: list[dict[str, Any]] = []
        self._record_audit(
            accion="session_created",
            detalle={"scopes": sorted(self._scopes)},
            resultado="ok",
            human_approved=None,
        )

    def _extract_dataset_allowlist(self) -> frozenset[str] | None:
        datasets = {
            s.split(":", 1)[0]
            for s in self._scopes
            if s in ALLOWED_DATASETS or ":" in s
        }
        return frozenset(datasets) if datasets else None

    @property
    def scopes(self) -> frozenset[str]:
        """Conjunto inmutable de permisos otorgados a la sesión."""
        return self._scopes

    @property
    def audit_log(self) -> tuple[dict[str, Any], ...]:
        """Retorna una copia inmutable (tupla) de la bitácora de auditoría."""
        return tuple(copy.deepcopy(entry) for entry in self._audit_log)

    def _record_audit(
        self,
        accion: str,
        detalle: dict[str, Any],
        resultado: str,
        human_approved: bool | None,
    ) -> None:
        self._audit_log.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "rut": self.rut,
                "accion": accion,
                "detalle": copy.deepcopy(detalle),
                "resultado": resultado,
                "human_approved": human_approved,
            }
        )

    def _validate_dataset(self, dataset: str) -> str:
        ds = dataset.strip().upper()
        if ds not in ALLOWED_DATASETS:
            raise ParametroInvalidoError(
                f"Dataset '{dataset}' no soportado. Permitidos: {sorted(ALLOWED_DATASETS)}"
            )
        if self._dataset_allowlist is not None and ds not in self._dataset_allowlist:
            raise PermissionError(
                f"La sesión no tiene privilegios sobre el dataset '{ds}'."
            )
        return ds

    def _has_action_privilege(self, action: str, dataset: str | None = None) -> bool:
        act = action.strip().lower()
        if act in self._scopes:
            return True
        if dataset is not None:
            ds = dataset.strip().upper()
            if ds in self._scopes or f"{ds}:{act}" in self._scopes:
                return True
        return False

    def cargar_resumen(self, dataset: str, resumen: dict[str, Any]) -> dict[str, Any]:
        """Almacena un resumen tributario en el espacio aislado del RUT."""
        ds = self._validate_dataset(dataset)
        if not isinstance(resumen, dict):
            raise ParametroInvalidoError("El resumen debe ser un diccionario.")

        stored = copy.deepcopy(resumen)
        self._summaries[ds] = stored

        if self.workspace_dir is not None:
            target = self.workspace_dir / f"{ds.lower()}.json"
            target.write_text(
                json.dumps(stored, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        self._record_audit(
            accion="cargar_resumen",
            detalle={"dataset": ds, "keys": sorted(stored.keys())},
            resultado="ok",
            human_approved=None,
        )
        return copy.deepcopy(stored)

    def obtener_resumen(self, dataset: str) -> dict[str, Any]:
        """Obtiene el resumen tributario aislado del RUT para un dataset."""
        ds = self._validate_dataset(dataset)
        if not self._has_action_privilege("read", ds):
            raise PermissionError(f"Sin permiso de lectura para '{ds}'.")

        data = copy.deepcopy(self._summaries[ds])
        self._record_audit(
            accion="obtener_resumen",
            detalle={"dataset": ds},
            resultado="ok",
            human_approved=None,
        )
        return data

    def listar_resumenes(self) -> dict[str, dict[str, Any]]:
        """Retorna una copia de todos los resúmenes cargados en la sesión."""
        return {
            ds: copy.deepcopy(data)
            for ds, data in self._summaries.items()
            if self._dataset_allowlist is None or ds in self._dataset_allowlist
        }

    def ejecutar_operacion(
        self,
        operacion: str,
        payload: dict[str, Any] | None = None,
        *,
        dataset: str | None = None,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Ejecuta una operación sensible exigiendo aprobación humana explícita y scope."""
        detalle = {
            "operacion": operacion,
            "dataset": dataset.strip().upper() if dataset else None,
            "payload_keys": sorted(payload.keys()) if isinstance(payload, dict) else [],
        }

        if not human_approved:
            self._record_audit(
                accion="ejecutar_operacion",
                detalle=detalle,
                resultado="blocked_human_approval_required",
                human_approved=False,
            )
            raise HumanApprovalRequiredError(
                f"La operación '{operacion}' para RUT {self.rut} requiere human_approved=True."
            )

        ds_norm: str | None = None
        if dataset is not None:
            ds_norm = self._validate_dataset(dataset)

        if not (
            self._has_action_privilege("submit", ds_norm)
            or self._has_action_privilege("write", ds_norm)
        ):
            self._record_audit(
                accion="ejecutar_operacion",
                detalle=detalle,
                resultado="blocked_insufficient_scope",
                human_approved=True,
            )
            raise PermissionError(
                f"La sesión para RUT {self.rut} no tiene scope suficiente ('write' o 'submit')."
            )

        resultado = {
            "rut": self.rut,
            "operacion": operacion,
            "dataset": ds_norm,
            "estado": "ejecutado",
            "human_approved": True,
            "payload": copy.deepcopy(payload) if payload is not None else {},
        }
        self._record_audit(
            accion="ejecutar_operacion",
            detalle=detalle,
            resultado="ok",
            human_approved=True,
        )
        return resultado
