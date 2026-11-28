"""Testes do ladder-core: contrato, comportamento, paridade com o TypeScript original e sensibilidade da paridade.

Executar a partir de ladder-core/:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import parity_cases  # noqa: E402
from ladder_core import cli, policy as P  # noqa: E402

try:
    import jsonschema  # noqa: E402
except ImportError:  # pragma: no cover
    jsonschema = None

SCHEMA = json.loads((ROOT / "contract" / "ladder-v1.schema.json").read_text(encoding="utf-8"))
TS_RUNNER = ROOT / "parity" / "ts" / "run_decide.ts"
TS_VENDOR = ROOT / "parity" / "ts" / "vendor" / "policy.ts"
PROVENANCE = ROOT / "PROVENANCE.json"

MODEL = {"provider": "anthropic", "modelId": "claude-haiku-5-5"}
MODEL_B = {"provider": "anthropic", "modelId": "claude-sonnet-5-5", "reasoningEffort": "high"}


def att(rung, status=None, oracle_pass=None, spent=0.0, role="rung", model=MODEL):
    verification = None if status is None else {"oracle_pass": oracle_pass, "status": status}
    return {"rung": rung, "role": role, "model": model, "verification": verification, "spent_lower_bound_usd": spent}


def ladder(global_max=1.0, rungs=2, **extra):
    spec = {
        "kind": "ladder",
        "rungs": [{"model": MODEL, "costShareCap": 0.5}, {"model": MODEL_B, "costShareCap": 1.0}][:rungs],
        "globalMaxCostUsd": global_max,
    }
    spec.update(extra)
    return spec


def decide(spec, history):
    return cli.handle_request({"schema": "ladder-decide-request-v1", "policy": spec, "history": history})


def _ts_available() -> bool:
    try:
        r = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=30)
        return r.returncode == 0
    except FileNotFoundError:
        return False


class ProvenanceTest(unittest.TestCase):
    def test_vendored_policy_matches_recorded_hash(self):
        record = json.loads(PROVENANCE.read_text(encoding="utf-8"))
        actual = hashlib.sha256(TS_VENDOR.read_bytes()).hexdigest()
        self.assertEqual(actual, record["sha256"], "policy.ts vendorizado foi alterado sem atualizar PROVENANCE.json")


@unittest.skipIf(jsonschema is None, "jsonschema não instalado")
class ContractSchemaTest(unittest.TestCase):
    def setUp(self):
        self.req_validator = jsonschema.Draft202012Validator({"$defs": SCHEMA["$defs"], **SCHEMA["request"]})
        self.res_validator = jsonschema.Draft202012Validator({"$defs": SCHEMA["$defs"], **SCHEMA["response"]})

    def test_generated_requests_conform_to_schema(self):
        for request in parity_cases.generate(n_per_kind=200):
            errors = list(self.req_validator.iter_errors(request))
            self.assertEqual(errors, [], f"requisição fora do contrato: {request}")

    def test_responses_conform_to_schema(self):
        for request in parity_cases.generate(n_per_kind=100):
            response = cli.handle_request(request)
            errors = list(self.res_validator.iter_errors(response))
            self.assertEqual(errors, [], f"resposta fora do contrato: {response}")

    def test_schema_rejects_unknown_kind(self):
        bad = {"schema": "ladder-decide-request-v1", "policy": {"kind": "magic"}, "history": []}
        self.assertTrue(list(self.req_validator.iter_errors(bad)))

    def test_schema_rejects_unknown_field(self):
        bad = {"schema": "ladder-decide-request-v1", "policy": ladder(), "history": [], "extra": 1}
        self.assertTrue(list(self.req_validator.iter_errors(bad)))


class PolicyBehaviourTest(unittest.TestCase):
    """Propriedades da política, independentes do TypeScript. Documentam a intenção, não só a paridade."""

    def test_first_step_runs_rung_zero_with_capped_budget(self):
        r = decide(ladder(global_max=2.0), [])
        self.assertTrue(r["ok"])
        self.assertEqual(r["decision"]["kind"], "run")
        self.assertEqual(r["decision"]["rung"], 0)
        self.assertAlmostEqual(r["decision"]["cap_usd"], 1.0)  # 2.0 * 0.5

    def test_fail_escalates_to_next_rung(self):
        r = decide(ladder(), [att(0, status="fail", oracle_pass=False, spent=0.1)])
        self.assertEqual(r["decision"]["kind"], "run")
        self.assertEqual(r["decision"]["rung"], 1)

    def test_provider_error_does_not_escalate_by_default(self):
        r = decide(ladder(), [att(0, status="provider_error", oracle_pass=False, spent=0.1)])
        self.assertEqual(r["decision"]["kind"], "stop")
        self.assertEqual(r["decision"]["outcome"], "inconclusive")

    def test_oracle_pass_is_solved_regardless_of_budget(self):
        r = decide(ladder(global_max=0.1), [att(0, status="pass", oracle_pass=True, spent=5.0)])
        self.assertEqual(r["decision"]["outcome"], "solved")

    def test_exhausted_budget_stops_before_next_rung(self):
        # Escalaria ao degrau 1, mas o saldo global já está esgotado: para com budget_exhausted.
        r = decide(ladder(global_max=1.0), [att(0, status="fail", oracle_pass=False, spent=1.0)])
        self.assertEqual(r["decision"]["outcome"], "budget_exhausted")

    def test_last_rung_does_not_escalate(self):
        r = decide(ladder(), [att(1, status="fail", oracle_pass=False, spent=0.1)])
        self.assertEqual(r["decision"]["outcome"], "unsolved")

    def test_missing_oracle_is_inconclusive(self):
        r = decide(ladder(), [att(0, status=None)])
        self.assertEqual(r["decision"], {"kind": "stop", "outcome": "inconclusive", "reason": "tentativa sem oráculo"})

    def test_empty_escalation_list_means_never_escalate(self):
        r = decide(ladder(escalateOnStatuses=[]), [att(0, status="fail", oracle_pass=False, spent=0.1)])
        self.assertEqual(r["decision"]["outcome"], "unsolved")

    def test_start_rung_is_honoured(self):
        r = decide(ladder(startRung=1), [])
        self.assertEqual(r["decision"]["rung"], 1)

    def test_invalid_start_rung_is_error(self):
        r = decide(ladder(startRung=5), [])
        self.assertEqual(r, {"ok": False, "error": "startRung 5 fora dos degraus 0..1"})

    def test_empty_ladder_is_error(self):
        r = decide(ladder(rungs=0), [])
        self.assertEqual(r, {"ok": False, "error": "ladder sem degraus"})

    def test_architect_editor_flow(self):
        spec = {
            "kind": "architect_editor",
            "architect": MODEL,
            "editor": MODEL_B,
            "globalMaxCostUsd": 1.0,
            "maxEditorAttempts": 1,
        }
        first = decide(spec, [])["decision"]
        self.assertEqual((first["role"], first["rung"]), ("architect", 0))
        second = decide(spec, [att(0, role="architect", status=None, spent=0.2)])["decision"]
        self.assertEqual((second["role"], second["rung"]), ("editor", 1))

    def test_unknown_kind_is_error(self):
        r = decide({"kind": "magic"}, [])
        self.assertEqual(r, {"ok": False, "error": "kind desconhecido: magic"})


class ProcessBoundaryTest(unittest.TestCase):
    """Executa o módulo como processo, como um adaptador o usaria."""

    def test_cli_round_trip_preserves_order_and_errors(self):
        reqs = [
            {"schema": "ladder-decide-request-v1", "policy": ladder(), "history": []},
            {"schema": "ladder-decide-request-v1", "policy": ladder(rungs=0), "history": []},
            {"schema": "outro", "policy": ladder(), "history": []},
        ]
        out = io.StringIO()
        cli.process_stream(io.StringIO("".join(json.dumps(r) + "\n" for r in reqs)), out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([x["ok"] for x in lines], [True, False, False])
        self.assertEqual(lines[1]["error"], "ladder sem degraus")
        self.assertEqual(lines[2]["error"], "schema desconhecido: outro")


@unittest.skipUnless(_ts_available(), "node não disponível: paridade não pode ser executada (falha fechada)")
class ParityWithTypeScriptTest(unittest.TestCase):
    """Compara, requisição a requisição, a implementação Python com a política TypeScript original."""

    @classmethod
    def setUpClass(cls):
        cls.requests = parity_cases.generate()
        cls.jsonl = parity_cases.to_jsonl(cls.requests)
        cls.ts_lines = cls._run_ts(cls.jsonl)
        cls.py_lines = cls._run_py_process(cls.jsonl)

    @staticmethod
    def _run_ts(payload: str) -> list[dict]:
        r = subprocess.run(
            ["node", "--no-warnings", "--experimental-strip-types", str(TS_RUNNER)],
            input=payload,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if r.returncode != 0:
            raise RuntimeError(f"runner TypeScript falhou: {r.stderr}")
        return [json.loads(x) for x in r.stdout.splitlines()]

    @staticmethod
    def _run_py_process(payload: str) -> list[dict]:
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        r = subprocess.run(
            [sys.executable, "-m", "ladder_core.cli"],
            input=payload,
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            env=env,
            timeout=600,
        )
        if r.returncode != 0:
            raise RuntimeError(f"ladder_core.cli falhou: {r.stderr}")
        return [json.loads(x) for x in r.stdout.splitlines()]

    def test_same_number_of_responses(self):
        self.assertEqual(len(self.ts_lines), len(self.requests))
        self.assertEqual(len(self.py_lines), len(self.requests))

    def test_every_response_identical(self):
        mismatches = [
            (i, ts, py) for i, (ts, py) in enumerate(zip(self.ts_lines, self.py_lines)) if ts != py
        ]
        self.assertEqual(
            mismatches[:3], [], f"{len(mismatches)} divergências de {len(self.requests)} casos (primeiras acima)"
        )

    def test_coverage_is_non_trivial(self):
        """Paridade só é evidência se os caminhos relevantes foram exercitados."""
        outcomes = Counter(r["decision"]["outcome"] for r in self.ts_lines if r.get("ok") and r["decision"]["kind"] == "stop")
        runs = [r["decision"] for r in self.ts_lines if r.get("ok") and r["decision"]["kind"] == "run"]
        errors = [r["error"] for r in self.ts_lines if not r.get("ok")]
        for outcome in ["solved", "unsolved", "inconclusive", "budget_exhausted"]:
            self.assertGreater(outcomes[outcome], 0, f"desfecho '{outcome}' nunca exercitado")
        self.assertGreater(sum(1 for d in runs if d["rung"] > 0), 50, "poucas escaladas exercitadas")
        self.assertGreater(len(errors), 0, "nenhum erro de configuração exercitado")
        self.assertTrue({"architect", "editor"} <= {d["role"] for d in runs}, "fluxo architect/editor não exercitado")


@unittest.skipUnless(_ts_available(), "node não disponível: teste de sensibilidade depende do TypeScript")
class ParitySensitivityTest(unittest.TestCase):
    """Prova que a paridade detecta uma mudança real de comportamento: uma mutação precisa ser pega."""

    def test_mutation_escalating_on_provider_error_is_detected(self):
        requests = parity_cases.generate(n_per_kind=300)
        jsonl = parity_cases.to_jsonl(requests)
        ts_lines = ParityWithTypeScriptTest._run_ts(jsonl)
        mutated = ["fail", "doom_loop", "budget_exceeded", "provider_error"]
        with mock.patch.object(P, "DEFAULT_ESCALATE_ON_STATUSES", mutated):
            py_lines = [cli.handle_request(r) for r in requests]
        divergences = sum(1 for ts, py in zip(ts_lines, py_lines) if ts != py)
        self.assertGreater(divergences, 0, "mutação não foi detectada: a paridade é cega a esse desvio")


if __name__ == "__main__":
    unittest.main()
