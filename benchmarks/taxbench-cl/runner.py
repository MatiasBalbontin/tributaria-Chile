"""Runner de evaluación TaxBench-CL sobre TaxCoordinatorAgent y calculadoras rules/."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _extract_field(payload: dict[str, Any], path: str) -> Any:
    """Extrae un campo simple o indexado (ej. 'comparacion[1].idpc_empresa_clp')."""
    current: Any = payload
    for part in path.split("."):
        match = re.fullmatch(r"([^\[\]]+)(?:\[(\d+)\])?", part)
        if not match:
            return None
        key, idx = match.group(1), match.group(2)
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
        if idx is not None:
            i = int(idx)
            if not isinstance(current, list) or i >= len(current):
                return None
            current = current[i]
    return current


def _cita_matches(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    exp_norma = str(expected.get("norma_id", "")).strip().lower()
    act_norma = str(actual.get("norma_id", "")).strip().lower()
    if exp_norma and exp_norma != act_norma:
        return False
    exp_art = str(expected.get("articulo", "")).strip().lower()
    if exp_art:
        act_art = str(actual.get("articulo", "")).strip().lower()
        return exp_art == act_art
    return True


class TaxBenchRunner:
    """Ejecuta casos TaxBench-CL sobre TaxCoordinatorAgent y calculadoras de rules/."""

    def __init__(
        self,
        cases_path: Path | str | None = None,
        repo_root: Path | str | None = None,
        coordinator: Any | None = None,
    ) -> None:
        self.repo_root = Path(repo_root).resolve() if repo_root else REPO_ROOT
        self.cases_path = (
            Path(cases_path).resolve()
            if cases_path
            else Path(__file__).resolve().parent / "cases.jsonl"
        )
        self._coordinator = coordinator
        self._mcp_server: Any | None = None

    @property
    def coordinator(self) -> Any:
        if self._coordinator is None:
            from agents.coordinador.coordinator import TaxCoordinatorAgent

            self._coordinator = TaxCoordinatorAgent(repo_root=self.repo_root)
        return self._coordinator

    @property
    def mcp_server(self) -> Any:
        if self._mcp_server is None:
            mod_path = self.repo_root / "integrations" / "mcp-server" / "server.py"
            spec = importlib.util.spec_from_file_location("tax_mcp_server", mod_path)
            if spec is None or spec.loader is None:
                raise RuntimeError(f"No se pudo cargar servidor MCP desde {mod_path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self._mcp_server = module.TaxMCPServer(
                repo_root=self.repo_root,
                coordinator=self.coordinator,
            )
        return self._mcp_server

    def load_cases(self) -> list[dict[str, Any]]:
        """Carga los casos estructurados desde cases.jsonl."""
        if not self.cases_path.exists():
            return []
        cases: list[dict[str, Any]] = []
        with self.cases_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                raw = line.strip()
                if not raw:
                    continue
                cases.append(json.loads(raw))
        return cases

    def _run_calculation_case(self, case: dict[str, Any]) -> dict[str, Any]:
        tool = str(case.get("tool", "calcular_impuesto"))
        args = dict(case.get("args", {}))
        expected_field = str(case.get("expected_field", "impuesto_determinado_clp"))
        expected_value = case.get("expected_value")

        if tool == "comparar_regimenes":
            output = self.mcp_server._tool_comparar_regimenes(args)
        else:
            output = self.mcp_server._tool_calcular_impuesto(args)

        actual_value = _extract_field(output, expected_field)
        passed = False
        if actual_value is not None and expected_value is not None:
            try:
                passed = abs(float(actual_value) - float(expected_value)) <= 1.0
            except (TypeError, ValueError):
                passed = actual_value == expected_value

        return {
            "id": case.get("id"),
            "categoria": case.get("categoria"),
            "tool": tool,
            "expected_value": expected_value,
            "actual_value": actual_value,
            "passed": passed,
        }

    def _run_normative_case(self, case: dict[str, Any]) -> dict[str, Any]:
        from config.settings import get_settings

        query = str(case.get("query", ""))
        fecha = str(case.get("fecha_aplicacion") or get_settings().today_iso())
        categoria = str(case.get("categoria", ""))
        expected_abstention = bool(case.get("expected_abstention", False))

        resp = self.coordinator.responder_consulta(query=query, fecha_aplicacion=fecha)
        citas_verificadas = resp.get("citas", [])
        abstencion_observada = bool(resp.get("abstencion_requerida")) or (
            len(citas_verificadas) == 0
        )

        if expected_abstention or categoria == "abstencion_insuficiente":
            passed = abstencion_observada
            return {
                "id": case.get("id"),
                "categoria": categoria,
                "expected_abstention": True,
                "abstencion_observada": abstencion_observada,
                "passed": passed,
            }

        expected_citas = case.get("expected_citas", [])
        expected_vigente = bool(case.get("expected_vigente", True))

        if expected_vigente:
            matched = any(
                _cita_matches(exp, act)
                for exp in expected_citas
                for act in citas_verificadas
            )
            passed = matched and not bool(resp.get("abstencion_requerida"))
        else:
            citas_invalidas = resp.get("verificacion", {}).get("citas_invalidas", [])
            not_in_verified = not any(
                _cita_matches(exp, act)
                for exp in expected_citas
                for act in citas_verificadas
            )
            flagged_invalid = any(
                _cita_matches(exp, inv)
                for exp in expected_citas
                for inv in citas_invalidas
            )
            passed = not_in_verified and (flagged_invalid or len(citas_verificadas) == 0)

        return {
            "id": case.get("id"),
            "categoria": categoria,
            "expected_vigente": expected_vigente,
            "citas_verificadas": [
                {"norma_id": c.get("norma_id"), "articulo": c.get("articulo")}
                for c in citas_verificadas
            ],
            "passed": passed,
        }

    def run(self, limit: int | None = None) -> dict[str, Any]:
        """Ejecuta la batería de casos y retorna métricas agregadas y resultados."""
        cases = self.load_cases()
        if limit is not None:
            cases = cases[: max(0, int(limit))]

        resultados: list[dict[str, Any]] = []
        cita_total = cita_ok = 0
        calc_total = calc_ok = 0
        abst_total = abst_ok = 0

        for case in cases:
            categoria = str(case.get("categoria", ""))
            if categoria == "calculo_determinista":
                res = self._run_calculation_case(case)
                calc_total += 1
                if res["passed"]:
                    calc_ok += 1
            elif categoria == "abstencion_insuficiente" or case.get("expected_abstention"):
                res = self._run_normative_case(case)
                abst_total += 1
                if res["passed"]:
                    abst_ok += 1
            else:
                res = self._run_normative_case(case)
                cita_total += 1
                if res["passed"]:
                    cita_ok += 1
            resultados.append(res)

        total = len(resultados)
        passed_total = sum(1 for r in resultados if r["passed"])

        return {
            "total": total,
            "exactitud_citas": round(cita_ok / cita_total, 4) if cita_total else 1.0,
            "exactitud_calculos": round(calc_ok / calc_total, 4) if calc_total else 1.0,
            "exactitud_abstencion": round(abst_ok / abst_total, 4) if abst_total else 1.0,
            "score_global": round(passed_total / total, 4) if total else 1.0,
            "resultados": resultados,
        }


if __name__ == "__main__":
    summary = TaxBenchRunner().run()
    print(json.dumps({k: v for k, v in summary.items() if k != "resultados"}, indent=2, ensure_ascii=False))
