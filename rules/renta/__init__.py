"""Submódulo de cálculo determinista de Impuesto a la Renta (DL N° 824 - LIR)."""

from .calculadora_renta import (
    calcular_gastos_rechazados,
    calcular_idpc,
    calcular_ppm,
    comparar_regimenes,
)

__all__ = [
    "calcular_idpc",
    "calcular_gastos_rechazados",
    "calcular_ppm",
    "comparar_regimenes",
]
