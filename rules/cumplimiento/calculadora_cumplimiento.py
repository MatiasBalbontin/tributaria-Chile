"""
Calculadora determinista de Cumplimiento Tributario (DL N° 830 - Código Tributario).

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


def calcular_prescripcion(
    anio_declaracion: int,
    declaracion_presentada: bool = True,
    maliciosamente_falsa: bool = False,
) -> Dict[str, Any]:
    """
    Determina el plazo de prescripción de la acción fiscalizadora del SII (Art. 200 CT).

    - Plazo ordinario: 3 años (declaración presentada y no maliciosamente falsa).
    - Plazo extraordinario: 6 años (sin declaración o declaración maliciosamente falsa).

    Args:
        anio_declaracion: Año tributario/declaración en que expiró el plazo legal de pago (>= 1900).
        declaracion_presentada: True si el contribuyente presentó la declaración.
        maliciosamente_falsa: True si la declaración presentada fuere maliciosamente falsa.

    Returns:
        Diccionario estandarizado con el tipo de plazo, años y año referencial de prescripción.
    """
    if anio_declaracion < 1900:
        raise ParametroInvalidoError("anio_declaracion debe ser >= 1900.")

    es_extraordinaria = (not declaracion_presentada) or bool(maliciosamente_falsa)
    plazo_anios = 6 if es_extraordinaria else 3
    tipo_prescripcion = "EXTRAORDINARIA_6_ANIOS" if es_extraordinaria else "ORDINARIA_3_ANIOS"
    anio_prescripcion = anio_declaracion + plazo_anios

    if not declaracion_presentada:
        causal = "No se presentó declaración de impuestos."
    elif maliciosamente_falsa:
        causal = "Declaración presentada calificada como maliciosamente falsa."
    else:
        causal = "Declaración presentada oportunamente y sin malicia."

    return {
        "resultado": {
            "tipo_prescripcion": tipo_prescripcion,
            "plazo_anios": plazo_anios,
            "anio_declaracion": anio_declaracion,
            "anio_prescripcion_referencial": anio_prescripcion,
            "causal": causal,
        },
        "formula": (
            "plazo_anios = 6 si (not declaracion_presentada OR maliciosamente_falsa) "
            "si no 3; anio_prescripcion = anio_declaracion + plazo_anios"
        ),
        "datos_utilizados": {
            "anio_declaracion": anio_declaracion,
            "declaracion_presentada": declaracion_presentada,
            "maliciosamente_falsa": maliciosamente_falsa,
        },
        "version_regla": "DL830-Art200-v1.0",
        "supuestos": [
            "El cómputo se inicia desde la expiración del plazo legal en que debió efectuarse el pago (Art. 200 inc. 1° CT).",
            "No incluye aumento de 3 meses por citación del Art. 63 ni prórroga adicional por devolución de carta certificada (Art. 200 inc. 4°).",
            "No considera interrupción ni suspensión de la prescripción (Art. 201 CT).",
        ],
        "respaldo_legal": "Art. 200 incisos 1° y 2° del D.L. N° 830 de 1974 (Código Tributario).",
    }


def calcular_reajuste_interes_ct(
    monto_impuesto: float,
    meses_atraso: int,
    ipc_acumulado: float = 0.0,
) -> Dict[str, Any]:
    """
    Calcula el reajuste por IPC e interés penal mensual del 1,5% por mora tributaria (Art. 53 CT).

    Args:
        monto_impuesto: Monto nominal del impuesto adeudado en CLP (>= 0).
        meses_atraso: Número de meses o fracción de mes de atraso (>= 0).
        ipc_acumulado: Variación acumulada del IPC en decimal (ej. 0.05 para 5%) (>= 0).

    Returns:
        Diccionario estandarizado con reajuste, impuesto reajustado, interés penal y total a pagar.
    """
    if monto_impuesto < 0:
        raise ParametroInvalidoError("monto_impuesto debe ser >= 0.")
    if meses_atraso < 0:
        raise ParametroInvalidoError("meses_atraso debe ser >= 0.")
    if ipc_acumulado < 0:
        raise ParametroInvalidoError("ipc_acumulado debe ser >= 0.")

    tasa_interes_mensual = 0.015
    reajuste = round(monto_impuesto * ipc_acumulado, 2)
    monto_reajustado = round(monto_impuesto + reajuste, 2)
    tasa_interes_acumulada = round(meses_atraso * tasa_interes_mensual, 6)
    interes_penal = round(monto_reajustado * tasa_interes_acumulada, 2)
    total_a_pagar = round(monto_reajustado + interes_penal, 2)

    return {
        "resultado": {
            "monto_impuesto_nominal": round(monto_impuesto, 2),
            "reajuste_ipc": reajuste,
            "monto_reajustado": monto_reajustado,
            "tasa_interes_mensual": tasa_interes_mensual,
            "tasa_interes_acumulada": tasa_interes_acumulada,
            "interes_penal": interes_penal,
            "total_a_pagar": total_a_pagar,
        },
        "formula": (
            "Monto_Reajustado = Monto_Impuesto * (1 + IPC_Acumulado); "
            "Interes = Monto_Reajustado * (0.015 * Meses_Atraso); "
            "Total = Monto_Reajustado + Interes"
        ),
        "datos_utilizados": {
            "monto_impuesto": monto_impuesto,
            "meses_atraso": meses_atraso,
            "ipc_acumulado": ipc_acumulado,
        },
        "version_regla": "DL830-Art53-v1.0",
        "supuestos": [
            "ipc_acumulado se expresa como fracción decimal (ej. 0.05 equivale a 5%).",
            "Se aplica tasa legal histórica de 1,5% por cada mes o fracción de mes sobre el monto reajustado (Art. 53 inc. 3° CT).",
            "No incluye multas del Art. 97 N° 2 o N° 11 ni eventuales condonaciones administrativas de SII/TGR.",
        ],
        "respaldo_legal": "Art. 53 incisos 1° y 3° del D.L. N° 830 de 1974 (Código Tributario).",
    }
