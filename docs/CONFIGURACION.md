# Configuración Centralizada (`config/settings.py`)

A partir de la versión **3.1.0**, **tributaria-Chile** centraliza todas las rutas del corpus, archivos de datos, parámetros operativos y derivación de fechas del sistema en [`config/settings.py`](../config/settings.py), eliminando rutas relativas hardcodeadas y fechas fijas en el código de aplicación.

---

## 1. Estructura de Configuración

El módulo expone tres dataclasses inmutables con validación en `__post_init__`:

- **`CorpusPaths`**: resuelve y valida las rutas absolutas (`pathlib.Path`) de `normativa/`, `index/`, `data/`, `monitoring/`, `rules/`, `schemas/`, `_sources/`, `temporal/` y archivos clave (`registro-vigencias.json`, `tasas-idpc-pro-pyme.json`, `hashes.json`, `metadata-completo.json`, etc.).
- **`OperationalSettings`**: centraliza versión de plataforma (`version`), metadatos del servidor MCP (`mcp_server_name`, `mcp_server_version`, `mcp_protocol_version`), `default_valor_utm`, `cache_ttl_seconds`, parámetros de *rate limiting* (`rate_limit_max_requests`, `rate_limit_window_seconds`) y `log_level`.
- **`Settings`**: agrupa `paths` y `operational`, lee overrides opcionales desde `scripts/config.yaml` (sección `paths:`) y expone helpers temporales basados en el reloj del sistema (`today()`, `today_iso()`, `current_year`, `default_anio_comercial`).

### Variables de entorno soportadas
- `TRIBUTARIA_CHILE_ROOT`: directorio raíz alternativo de instalación del corpus.
- `TRIBUTARIA_LOG_LEVEL`: nivel de logging (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`).

---

## 2. Inyección de Dependencias por Constructor

Tanto `TemporalEngine` como `TaxMCPServer` reciben su configuración y rutas por constructor, manteniendo compatibilidad hacia atrás cuando se instancian sin argumentos:

```python
from config.settings import get_settings
from temporal.engine import TemporalEngine
from integrations.mcp_server.server import TaxMCPServer

settings = get_settings(repo_root="/ruta/alternativa/tributaria-chile")
engine = TemporalEngine(settings=settings)
server = TaxMCPServer(settings=settings, temporal_engine=engine)
```

También es posible inyectar rutas específicas en `TemporalEngine`:

```python
engine = TemporalEngine(
    base_dir="/ruta/custom",
    vigencias_path="/ruta/custom/temporal/vigencias/registro-vigencias.json",
    tasas_path="/ruta/custom/data/tasas/tasas-idpc-pro-pyme.json",
    hashes_path="/ruta/custom/index/hashes.json",
)
```
