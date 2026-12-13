"""Conectores de ingesta normativa (BCN Ley Chile y SII)."""

from pipelines.ingestion.bcn_connector import BCNNormaDocument, fetch_norma, parse_bcn_html
from pipelines.ingestion.sii_connector import (
    SIICatalogEntry,
    fetch_sii_catalog,
    parse_sii_catalog_html,
)

__all__ = [
    "BCNNormaDocument",
    "SIICatalogEntry",
    "fetch_norma",
    "fetch_sii_catalog",
    "parse_bcn_html",
    "parse_sii_catalog_html",
]
