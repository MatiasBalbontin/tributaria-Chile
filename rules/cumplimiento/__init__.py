"""Submódulo de cálculo determinista de Cumplimiento Tributario (DL N° 830 - CT)."""

from .calculadora_cumplimiento import (
    calcular_prescripcion,
    calcular_reajuste_interes_ct,
)

__all__ = [
    "calcular_prescripcion",
    "calcular_reajuste_interes_ct",
]
