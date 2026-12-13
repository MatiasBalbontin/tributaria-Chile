"""Manejador REST en Python puro (TaxAPIApp) y servidor HTTP opcional."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from config.settings import get_settings
from integrations.sdk.tributaria_client import TributariaClient
from utils.exceptions import ParametroInvalidoError

API_VERSION = get_settings().operational.version

_ROUTES: dict[str, set[str]] = {
    "/health": {"GET"},
    "/normativa/buscar": {"POST"},
    "/vigencia": {"POST"},
    "/calcular/idpc": {"POST"},
    "/calcular/iva": {"POST"},
}


def _require_fields(payload: dict[str, Any], required: tuple[str, ...]) -> None:
    missing = [field for field in required if field not in payload or payload[field] is None]
    if missing:
        raise ParametroInvalidoError(f"Campos requeridos faltantes: {', '.join(missing)}")


class TaxAPIApp:
    """Aplicación REST sin dependencias externas que delega en TributariaClient."""

    def __init__(
        self,
        client: TributariaClient | None = None,
        repo_root: str | Path | None = None,
    ) -> None:
        self.client = client if client is not None else TributariaClient(repo_root=repo_root)

    def handle_request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Procesa una petición HTTP lógica y retorna (status_code, json_dict)."""
        norm_method = method.strip().upper()
        norm_path = path.split("?", 1)[0].rstrip("/") or "/"

        if norm_path not in _ROUTES:
            return 404, {"error": "Ruta no encontrada", "path": norm_path}

        if norm_method not in _ROUTES[norm_path]:
            return 405, {
                "error": f"Método {norm_method} no permitido para {norm_path}",
                "allowed_methods": sorted(_ROUTES[norm_path]),
            }

        payload = body if body is not None else {}
        if not isinstance(payload, dict):
            return 400, {"error": "El cuerpo de la petición debe ser un objeto JSON."}

        try:
            if norm_path == "/health":
                return 200, {"status": "ok", "version": API_VERSION}

            if norm_path == "/normativa/buscar":
                _require_fields(payload, ("query",))
                query = str(payload["query"])
                tributo = payload.get("tributo")
                top_k = int(payload.get("top_k", 5))
                resultados = self.client.buscar_normativa(
                    query=query,
                    tributo=str(tributo) if tributo is not None else None,
                    top_k=top_k,
                )
                return 200, {"resultados": resultados, "total": len(resultados)}

            if norm_path == "/vigencia":
                _require_fields(payload, ("norma_id", "fecha_aplicacion"))
                res = self.client.consultar_vigencia(
                    norma_id=str(payload["norma_id"]),
                    fecha_aplicacion=str(payload["fecha_aplicacion"]),
                )
                return 200, res

            if norm_path == "/calcular/idpc":
                _require_fields(payload, ("renta_liquida_imponible", "regimen"))
                default_anio = get_settings().default_anio_comercial
                res = self.client.calcular_idpc(
                    renta_liquida_imponible=float(payload["renta_liquida_imponible"]),
                    regimen=str(payload["regimen"]),
                    anio_comercial=int(payload.get("anio_comercial", default_anio)),
                )
                return 200, res

            if norm_path == "/calcular/iva":
                _require_fields(payload, ("debito_fiscal", "credito_fiscal"))
                default_utm = get_settings().operational.default_valor_utm
                res = self.client.calcular_iva(
                    debito_fiscal=float(payload["debito_fiscal"]),
                    credito_fiscal=float(payload["credito_fiscal"]),
                    remanente_anterior_utm=float(payload.get("remanente_anterior_utm", 0.0)),
                    valor_utm=float(payload.get("valor_utm", default_utm)),
                )
                return 200, res

        except (ValueError, TypeError) as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:  # pragma: no cover - resguardo genérico
            return 500, {"error": f"Error interno: {exc}"}

        return 404, {"error": "Ruta no encontrada", "path": norm_path}


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    app: TaxAPIApp | None = None,
) -> HTTPServer:
    """Crea una instancia de HTTPServer vinculada a TaxAPIApp."""
    api_app = app if app is not None else TaxAPIApp()

    class _Handler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            status, resp = api_app.handle_request("GET", self.path, None)
            self._send_json(status, resp)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0") or 0)
            body: dict[str, Any] | None = None
            if length > 0:
                raw = self.rfile.read(length)
                try:
                    decoded = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    self._send_json(400, {"error": "JSON inválido en el cuerpo de la petición."})
                    return
                if not isinstance(decoded, dict):
                    self._send_json(400, {"error": "El cuerpo debe ser un objeto JSON."})
                    return
                body = decoded
            status, resp = api_app.handle_request("POST", self.path, body)
            self._send_json(status, resp)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return HTTPServer((host, port), _Handler)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    app: TaxAPIApp | None = None,
) -> None:
    """Inicia el servidor HTTP síncrono hasta interrupción."""
    server = create_server(host=host, port=port, app=app)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
