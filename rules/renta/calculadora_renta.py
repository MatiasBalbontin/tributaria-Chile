"""
Calculadora determinista de Impuesto a la Renta (DL N° 824 - LIR).

Consulta dinámicamente las tasas vigentes en data/tasas/tasas-idpc-pro-pyme.json
y retorna diccionarios auditados con:
    - resultado
    - formula
    - datos_utilizados
    - version_regla
    - supuestos
    - respaldo_legal
"""

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from config.settings import get_settings
from utils.exceptions import (
    ParametroInvalidoError,
    PeriodoSinTasaError,
    RegimenInvalidoError,
)

_SETTINGS = get_settings()
_TASAS_JSON_PATH = _SETTINGS.paths.tasas_idpc_file

_LIMITE_INGRESOS_PYME_UF = 75000.0


def _cargar_tasas() -> Dict[str, Any]:
    """Carga el catálogo parametrizado de tasas desde data/tasas/tasas-idpc-pro-pyme.json."""
    with _TASAS_JSON_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _obtener_tasa_idpc(regimen: str, anio_comercial: int) -> Tuple[float, Dict[str, Any]]:
    """
    Obtiene la tasa de IDPC y metadatos del período aplicable para un régimen y año comercial.
    """
    codigo = regimen.strip().upper()
    if codigo not in {"14A", "14D3", "14D8"}:
        raise RegimenInvalidoError(f"Régimen '{regimen}' no soportado. Valores válidos: 14A, 14D3, 14D8.")

    catalogo = _cargar_tasas()
    regimen_data = catalogo["regimenes"][codigo]

    for periodo in regimen_data["periodos"]:
        desde = periodo["anio_comercial_desde"]
        hasta = periodo["anio_comercial_hasta"]
        if anio_comercial >= desde and (hasta is None or anio_comercial <= hasta):
            return float(periodo["tasa"]), {
                "nombre_regimen": regimen_data["nombre"],
                "es_transitoria": periodo["es_transitoria"],
                "base_legal": periodo["base_legal"],
                "condiciones_transitorias": periodo["condiciones_transitorias"],
            }

    raise PeriodoSinTasaError(
        f"No existe tasa parametrizada para el régimen '{codigo}' en el año comercial {anio_comercial}."
    )


def calcular_idpc(
    renta_liquida_imponible: float,
    regimen: str,
    anio_comercial: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Calcula el Impuesto de Primera Categoría (IDPC) según régimen tributario y año comercial.

    Args:
        renta_liquida_imponible: Base imponible del IDPC (si <= 0, el impuesto es 0).
        regimen: Código de régimen ('14A', '14D3' o '14D8').
        anio_comercial: Año comercial de devengo de la renta (por defecto el año actual).

    Returns:
        Diccionario estandarizado con el IDPC calculado y su respaldo normativo.
    """
    if anio_comercial is None:
        anio_comercial = date.today().year
    codigo = regimen.strip().upper()
    tasa, info_periodo = _obtener_tasa_idpc(codigo, anio_comercial)

    base_imponible = max(0.0, float(renta_liquida_imponible))
    impuesto_idpc = round(base_imponible * tasa, 2)

    return {
        "resultado": {
            "regimen": codigo,
            "anio_comercial": anio_comercial,
            "base_imponible": round(base_imponible, 2),
            "tasa_idpc": tasa,
            "impuesto_idpc": impuesto_idpc,
            "es_tasa_transitoria": info_periodo["es_transitoria"],
        },
        "formula": "IDPC = max(0, Renta_Liquida_Imponible) * Tasa_IDPC(regimen, anio_comercial)",
        "datos_utilizados": {
            "renta_liquida_imponible": renta_liquida_imponible,
            "regimen": codigo,
            "anio_comercial": anio_comercial,
        },
        "version_regla": f"DL824-IDPC-{codigo}-{anio_comercial}-v1.0",
        "supuestos": [
            f"Régimen aplicado: {info_periodo['nombre_regimen']}.",
            info_periodo["condiciones_transitorias"],
            "Si la renta líquida imponible es <= 0 (pérdida tributaria), el IDPC determinado es 0.",
        ],
        "respaldo_legal": info_periodo["base_legal"],
    }


def calcular_gastos_rechazados(
    monto: float,
    atribuible_a_socio: bool = False,
    tasa_igc_socio: float = 0.0,
) -> Dict[str, Any]:
    """
    Calcula la tributación de gastos rechazados conforme al Art. 21 de la LIR.

    - No atribuible a propietario (inciso 1°): Impuesto Único del 40%.
    - Atribuible a propietario (inciso 3°): Impuesto Global Complementario (tasa_igc_socio)
      más recargo del 10%.

    Args:
        monto: Monto del gasto rechazado (>= 0).
        atribuible_a_socio: True si el gasto es atribuible a un propietario/socio/accionista.
        tasa_igc_socio: Tasa marginal/aplicable de IGC del socio en decimal (0.0 a 1.0).

    Returns:
        Diccionario estandarizado con el impuesto determinado y desglose.
    """
    if monto < 0:
        raise ParametroInvalidoError("monto debe ser >= 0.")
    if not (0.0 <= tasa_igc_socio <= 1.0):
        raise ParametroInvalidoError("tasa_igc_socio debe estar entre 0.0 y 1.0.")

    if not atribuible_a_socio:
        tasa_unica = 0.40
        impuesto_total = round(monto * tasa_unica, 2)
        resultado = {
            "tipo_tributacion": "IMPUESTO_UNICO_40",
            "monto_base": round(monto, 2),
            "tasa_aplicada": tasa_unica,
            "impuesto_igc": 0.0,
            "recargo_10": 0.0,
            "impuesto_total": impuesto_total,
        }
        formula = "Impuesto_Unico = Monto * 0.40"
        respaldo_legal = "Art. 21 inciso 1° del D.L. N° 824 (LIR)."
        supuestos = [
            "Gasto rechazado del Art. 21 inc. 1° no atribuible a propietario en particular.",
            "Se aplica tasa única del 40% de cargo de la empresa.",
        ]
    else:
        tasa_recargo = 0.10
        impuesto_igc = round(monto * tasa_igc_socio, 2)
        recargo_10 = round(monto * tasa_recargo, 2)
        impuesto_total = round(impuesto_igc + recargo_10, 2)
        resultado = {
            "tipo_tributacion": "IGC_MAS_RECARGO_10",
            "monto_base": round(monto, 2),
            "tasa_aplicada": round(tasa_igc_socio + tasa_recargo, 4),
            "impuesto_igc": impuesto_igc,
            "recargo_10": recargo_10,
            "impuesto_total": impuesto_total,
        }
        formula = "Impuesto_Total = Monto * tasa_igc_socio + Monto * 0.10"
        respaldo_legal = "Art. 21 inciso 3° del D.L. N° 824 (LIR)."
        supuestos = [
            "Gasto rechazado atribuible a socio, accionista o propietario (beneficio directo).",
            "Se grava con Impuesto Global Complementario según tasa_igc_socio más recargo del 10%.",
        ]

    return {
        "resultado": resultado,
        "formula": formula,
        "datos_utilizados": {
            "monto": monto,
            "atribuible_a_socio": atribuible_a_socio,
            "tasa_igc_socio": tasa_igc_socio,
        },
        "version_regla": "DL824-Art21-v1.0",
        "supuestos": supuestos,
        "respaldo_legal": respaldo_legal,
    }


def calcular_ppm(
    ingresos_brutos: float,
    tasa_ppm: float = 0.0025,
) -> Dict[str, Any]:
    """
    Calcula el Pago Provisional Mensual Obligatorio (PPM) conforme al Art. 84 de la LIR.

    Args:
        ingresos_brutos: Ingresos brutos percibidos o devengados del mes (>= 0).
        tasa_ppm: Tasa de PPM aplicable en decimal (por defecto 0.0025 = 0,25%).

    Returns:
        Diccionario estandarizado con el monto de PPM a pagar.
    """
    if ingresos_brutos < 0:
        raise ParametroInvalidoError("ingresos_brutos debe ser >= 0.")
    if not (0.0 <= tasa_ppm <= 1.0):
        raise ParametroInvalidoError("tasa_ppm debe estar entre 0.0 y 1.0.")

    ppm_a_pagar = round(ingresos_brutos * tasa_ppm, 2)

    return {
        "resultado": {
            "ingresos_brutos": round(ingresos_brutos, 2),
            "tasa_ppm": tasa_ppm,
            "ppm_a_pagar": ppm_a_pagar,
        },
        "formula": "PPM = Ingresos_Brutos * Tasa_PPM",
        "datos_utilizados": {
            "ingresos_brutos": ingresos_brutos,
            "tasa_ppm": tasa_ppm,
        },
        "version_regla": "DL824-Art84-v1.0",
        "supuestos": [
            "Tasa por defecto de 0,25% corresponde al PPM base Pro Pyme General (ingresos <= 50.000 UF).",
            "No considera suspensión de PPM por pérdida tributaria ni tasa variable del Art. 84 letra a).",
        ],
        "respaldo_legal": "Art. 84 letra a) del D.L. N° 824 (LIR).",
    }


def comparar_regimenes(
    ingresos_anuales_uf: float,
    utilidad_tributaria: float,
    anio_comercial: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Compara la carga de IDPC y elegibilidad referencial entre los regímenes 14A, 14D3 y 14D8.

    Args:
        ingresos_anuales_uf: Ingresos brutos anuales del giro expresados en UF (>= 0).
        utilidad_tributaria: Utilidad / base imponible tributaria estimada.
        anio_comercial: Año comercial de análisis (por defecto el año actual).

    Returns:
        Diccionario estandarizado con la comparación de los tres regímenes.
    """
    if anio_comercial is None:
        anio_comercial = date.today().year
    if ingresos_anuales_uf < 0:
        raise ParametroInvalidoError("ingresos_anuales_uf debe ser >= 0.")

    cumple_tope_pyme = ingresos_anuales_uf <= _LIMITE_INGRESOS_PYME_UF

    regimenes_config = {
        "14A": {
            "elegible": True,
            "motivo": "Sin tope de ingresos anuales; régimen general por defecto.",
            "credito_propietarios": "65% parcial (100% con convenio vigente).",
        },
        "14D3": {
            "elegible": cumple_tope_pyme,
            "motivo": (
                f"Ingresos <= {_LIMITE_INGRESOS_PYME_UF:,.0f} UF."
                if cumple_tope_pyme
                else f"Supera tope referencial de {_LIMITE_INGRESOS_PYME_UF:,.0f} UF."
            ),
            "credito_propietarios": "100% total contra impuestos finales.",
        },
        "14D8": {
            "elegible": cumple_tope_pyme,
            "motivo": (
                f"Ingresos <= {_LIMITE_INGRESOS_PYME_UF:,.0f} UF (sujeto a que socios sean contribuyentes de impuestos finales)."
                if cumple_tope_pyme
                else f"Supera tope referencial de {_LIMITE_INGRESOS_PYME_UF:,.0f} UF."
            ),
            "credito_propietarios": "N/A (empresa exenta de IDPC; tributación directa en propietarios).",
        },
    }

    comparativa: Dict[str, Dict[str, Any]] = {}
    elegibles = []

    for codigo, cfg in regimenes_config.items():
        calculo = calcular_idpc(utilidad_tributaria, codigo, anio_comercial)["resultado"]
        comparativa[codigo] = {
            "elegible": cfg["elegible"],
            "motivo_elegibilidad": cfg["motivo"],
            "tasa_idpc": calculo["tasa_idpc"],
            "idpc_empresa": calculo["impuesto_idpc"],
            "es_tasa_transitoria": calculo["es_tasa_transitoria"],
            "credito_propietarios": cfg["credito_propietarios"],
        }
        if cfg["elegible"]:
            elegibles.append((codigo, calculo["impuesto_idpc"]))

    # Determina el régimen elegible con menor IDPC a nivel de empresa
    regimen_menor_idpc = min(elegibles, key=lambda item: item[1])[0]

    return {
        "resultado": {
            "anio_comercial": anio_comercial,
            "ingresos_anuales_uf": ingresos_anuales_uf,
            "utilidad_tributaria": round(utilidad_tributaria, 2),
            "regimenes": comparativa,
            "regimen_menor_idpc_empresa": regimen_menor_idpc,
        },
        "formula": "Comparación de IDPC(regimen, anio_comercial) y elegibilidad por tope de 75.000 UF",
        "datos_utilizados": {
            "ingresos_anuales_uf": ingresos_anuales_uf,
            "utilidad_tributaria": utilidad_tributaria,
            "anio_comercial": anio_comercial,
        },
        "version_regla": f"DL824-Art14-Comparativa-{anio_comercial}-v1.0",
        "supuestos": [
            "Tope de 75.000 UF evaluado de forma referencial sobre ingresos_anuales_uf (en ley aplica promedio de 3 ejercicios y reglas de relación).",
            "La comparación considera únicamente el IDPC a nivel de empresa; la carga total depende de la tasa de IGC/IA de los propietarios.",
            "Para 14D8 se asume que todos los propietarios son contribuyentes de impuestos finales.",
        ],
        "respaldo_legal": "Art. 14 letras A, D N° 3 y D N° 8 del D.L. N° 824 (LIR); Ley N° 21.578 y Ley N° 21.713.",
    }
