"""
Calculadora determinista de IVA (DL N° 825 - Ley sobre Impuesto a las Ventas y Servicios).

Todas las funciones retornan un diccionario auditado con:
    - resultado
    - formula
    - datos_utilizados
    - version_regla
    - supuestos
    - respaldo_legal
"""

from typing import Any, Dict

from utils.exceptions import ParametroInvalidoError


def calcular_iva_mensual(
    debito_fiscal: float,
    credito_fiscal: float,
    remanente_anterior_utm: float = 0.0,
    valor_utm: float = 68000.0,
) -> Dict[str, Any]:
    """
    Calcula el IVA mensual a pagar o el remanente de crédito fiscal en UTM (Art. 27 DL 825).

    Args:
        debito_fiscal: Débito fiscal del período en CLP (>= 0).
        credito_fiscal: Crédito fiscal del período en CLP (>= 0).
        remanente_anterior_utm: Remanente de crédito fiscal del período anterior en UTM (>= 0).
        valor_utm: Valor de la UTM del período de declaración en CLP (> 0).

    Returns:
        Diccionario estandarizado con el resultado del cálculo y su respaldo normativo.
    """
    if debito_fiscal < 0 or credito_fiscal < 0 or remanente_anterior_utm < 0:
        raise ParametroInvalidoError(
            "debito_fiscal, credito_fiscal y remanente_anterior_utm deben ser >= 0."
        )
    if valor_utm <= 0:
        raise ParametroInvalidoError("valor_utm debe ser > 0.")

    remanente_anterior_clp = round(remanente_anterior_utm * valor_utm, 2)
    credito_fiscal_total_clp = round(credito_fiscal + remanente_anterior_clp, 2)
    diferencia_clp = round(debito_fiscal - credito_fiscal_total_clp, 2)

    if diferencia_clp > 0:
        estado = "IVA_A_PAGAR"
        iva_a_pagar_clp = diferencia_clp
        iva_a_pagar_utm = round(diferencia_clp / valor_utm, 4)
        remanente_siguiente_clp = 0.0
        remanente_siguiente_utm = 0.0
    else:
        estado = "REMANENTE_CREDITO_FISCAL"
        iva_a_pagar_clp = 0.0
        iva_a_pagar_utm = 0.0
        remanente_siguiente_clp = round(abs(diferencia_clp), 2)
        remanente_siguiente_utm = round(remanente_siguiente_clp / valor_utm, 4)

    return {
        "resultado": {
            "estado": estado,
            "iva_a_pagar_clp": iva_a_pagar_clp,
            "iva_a_pagar_utm": iva_a_pagar_utm,
            "remanente_siguiente_clp": remanente_siguiente_clp,
            "remanente_siguiente_utm": remanente_siguiente_utm,
            "remanente_anterior_clp": remanente_anterior_clp,
            "credito_fiscal_total_clp": credito_fiscal_total_clp,
        },
        "formula": (
            "IVA_Neto = Debito_Fiscal - (Credito_Fiscal + Remanente_Anterior_UTM * Valor_UTM); "
            "si IVA_Neto > 0 -> IVA a pagar; si IVA_Neto <= 0 -> Remanente_UTM = |IVA_Neto| / Valor_UTM"
        ),
        "datos_utilizados": {
            "debito_fiscal": debito_fiscal,
            "credito_fiscal": credito_fiscal,
            "remanente_anterior_utm": remanente_anterior_utm,
            "valor_utm": valor_utm,
        },
        "version_regla": "DL825-Art27-v1.0",
        "supuestos": [
            "valor_utm corresponde a la UTM vigente en el período tributario de declaración (F29).",
            "No incluye proporcionalidad de crédito fiscal por operaciones exentas o no gravadas (Art. 23 N° 3).",
            "No considera postergación de pago de IVA (Art. 64 inciso 3°).",
        ],
        "respaldo_legal": "Arts. 20, 23, 27 y 64 del D.L. N° 825 de 1974 (LIVS).",
    }


def evaluar_devolucion_art27bis(
    periodos_consecutivos_remanente: int,
    origen_activo_fijo: bool,
    remanente_activo_fijo: float,
) -> Dict[str, Any]:
    """
    Evalúa la procedencia de devolución o imputación de remanente de crédito fiscal
    por adquisición de activo fijo (Art. 27 bis DL 825).

    Requiere al menos 2 períodos tributarios consecutivos acumulando remanente
    originado en activo fijo con monto positivo.

    Args:
        periodos_consecutivos_remanente: Número de períodos mensuales consecutivos con remanente (>= 0).
        origen_activo_fijo: Indica si el remanente proviene de adquisiciones de activo fijo.
        remanente_activo_fijo: Monto del remanente atribuible a activo fijo (>= 0).

    Returns:
        Diccionario estandarizado con la evaluación de procedencia y monto elegible.
    """
    if periodos_consecutivos_remanente < 0:
        raise ParametroInvalidoError("periodos_consecutivos_remanente debe ser >= 0.")
    if remanente_activo_fijo < 0:
        raise ParametroInvalidoError("remanente_activo_fijo debe ser >= 0.")

    cumple_periodos = periodos_consecutivos_remanente >= 2
    cumple_origen = bool(origen_activo_fijo)
    cumple_monto = remanente_activo_fijo > 0

    requisitos_cumplidos = []
    requisitos_incumplidos = []

    if cumple_periodos:
        requisitos_cumplidos.append("periodos_consecutivos >= 2")
    else:
        requisitos_incumplidos.append("periodos_consecutivos < 2 (mínimo exigido: 2 períodos consecutivos)")

    if cumple_origen:
        requisitos_cumplidos.append("origen_activo_fijo == True")
    else:
        requisitos_incumplidos.append("origen_activo_fijo == False (debe provenir de activo fijo)")

    if cumple_monto:
        requisitos_cumplidos.append("remanente_activo_fijo > 0")
    else:
        requisitos_incumplidos.append("remanente_activo_fijo <= 0 (debe existir monto positivo)")

    procede_devolucion = cumple_periodos and cumple_origen and cumple_monto
    monto_devolucion_elegible = round(remanente_activo_fijo, 2) if procede_devolucion else 0.0

    return {
        "resultado": {
            "procede_devolucion": procede_devolucion,
            "monto_devolucion_elegible": monto_devolucion_elegible,
            "requisitos_cumplidos": requisitos_cumplidos,
            "requisitos_incumplidos": requisitos_incumplidos,
        },
        "formula": (
            "procede_devolucion = (periodos_consecutivos_remanente >= 2) "
            "AND origen_activo_fijo AND (remanente_activo_fijo > 0)"
        ),
        "datos_utilizados": {
            "periodos_consecutivos_remanente": periodos_consecutivos_remanente,
            "origen_activo_fijo": origen_activo_fijo,
            "remanente_activo_fijo": remanente_activo_fijo,
        },
        "version_regla": "DL825-Art27bis-v1.0",
        "supuestos": [
            "Aplica requisito vigente de 2 o más períodos tributarios consecutivos (modificación Ley N° 21.210).",
            "Se asume que remanente_activo_fijo ya corresponde a la proporción imputable a bienes del activo fijo.",
            "Sujeto a solicitud ante el SII y verificación de operaciones gravadas.",
        ],
        "respaldo_legal": "Art. 27 bis del D.L. N° 825 de 1974 (LIVS), modificado por Ley N° 21.210.",
    }
