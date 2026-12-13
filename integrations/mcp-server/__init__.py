"""Servidor MCP (Model Context Protocol) para tributaria-Chile."""

from pathlib import Path
import importlib.util
import sys

_SERVER_PATH = Path(__file__).resolve().parent / "server.py"
_SPEC = importlib.util.spec_from_file_location("tax_mcp_server", _SERVER_PATH)
if _SPEC and _SPEC.loader:
    _MOD = importlib.util.module_from_spec(_SPEC)
    sys.modules.setdefault("tax_mcp_server", _MOD)
    _SPEC.loader.exec_module(_MOD)
    TaxMCPServer = _MOD.TaxMCPServer
else:  # pragma: no cover
    raise ImportError("No se pudo cargar TaxMCPServer desde integrations/mcp-server/server.py")

__all__ = ["TaxMCPServer"]
