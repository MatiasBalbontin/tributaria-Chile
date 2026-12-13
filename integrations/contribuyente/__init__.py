"""Capa aislada por contribuyente (RUT) con bitácora inmutable y aprobación humana."""

from integrations.contribuyente.connector import (
    ALLOWED_DATASETS,
    ALLOWED_SCOPES,
    ContribuyenteSession,
    HumanApprovalRequiredError,
    normalizar_rut,
    validar_rut_chileno,
)

__all__ = [
    "ALLOWED_DATASETS",
    "ALLOWED_SCOPES",
    "ContribuyenteSession",
    "HumanApprovalRequiredError",
    "normalizar_rut",
    "validar_rut_chileno",
]
