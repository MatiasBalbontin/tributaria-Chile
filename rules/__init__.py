"""
Motor determinista de cálculo tributario chileno (Fase 4 - tributaria-Chile).

Agrupa calculadoras auditadas para:
    - IVA (DL N° 825): rules.iva
    - Impuesto a la Renta (DL N° 824): rules.renta
    - Cumplimiento Tributario (DL N° 830): rules.cumplimiento
"""

from .cumplimiento import (
    calcular_prescripcion,
    calcular_reajuste_interes_ct,
)
from .iva import (
    calcular_iva_mensual,
    evaluar_devolucion_art27bis,
)
from .renta import (
    calcular_gastos_rechazados,
    calcular_idpc,
    calcular_ppm,
    comparar_regimenes,
)

__all__ = [
    "calcular_iva_mensual",
    "evaluar_devolucion_art27bis",
    "calcular_idpc",
    "calcular_gastos_rechazados",
    "calcular_ppm",
    "comparar_regimenes",
    "calcular_prescripcion",
    "calcular_reajuste_interes_ct",
]
