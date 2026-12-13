"""Submódulo de cálculo determinista de IVA (DL N° 825)."""

from .calculadora_iva import (
    calcular_iva_mensual,
    evaluar_devolucion_art27bis,
)

__all__ = [
    "calcular_iva_mensual",
    "evaluar_devolucion_art27bis",
]
