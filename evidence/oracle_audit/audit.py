"""Auditoria dos oráculos do corpus dv-eval.

Três verificações, todas reproduzíveis (seed fixa, sem chamadas a modelos):

A. Sanidade: stub do workspace deve FALHAR; referência (offline/strong) deve PASSAR; variante errada
   (offline/cheap, quando existe) deve FALHAR; e o veredito deve ser estável em repetições.

B. Invariância a reescrita (falso positivo ao contrário): a referência reescrita pelo AST (mesma semântica,
   formatação e comentários diferentes) deve continuar PASSANDO. Se falhar, o oráculo depende de detalhes
   de implementação, não de comportamento.

C. Teste de mutação (falso negativo): mutantes com UMA alteração de operador, constante ou condição são
   gerados a partir da referência. Um mutante que o oráculo aceita é um "sobrevivente": ou é equivalente
   (mesma semântica observável) ou o oráculo é fraco. Sobreviventes são listados para revisão manual.

O procedimento replica verifier.ts: workDir = cópia do workspace com os arquivos do candidato por cima;
oracle copiado para diretório separado; comando executado com cwd=workDir e PYTHONPATH=workDir;
saída 0 = PASS, 1 = FAIL, outra/timeout = NO_VERDICT.
"""

from __future__ import annotations

import ast
import json
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CORPUS = Path("/home/user/oigorbrito/dv-agent/packages/dv-eval/corpus")
OUT = Path(__file__).resolve().parent / "results"
SEED = 20261129
MAX_MUTANTS_PER_TASK = 150
TIMEOUT_S = 30


def run_oracle(task_dir: Path, candidate: dict[str, str], workspace_dir: Path) -> dict:
    """Roda check.py contra um candidato: arquivos do workspace + overrides em `candidate` (rel -> texto)."""
    with tempfile.TemporaryDirectory(prefix="oracle-audit-") as tmp:
        tmp = Path(tmp)
        work = tmp / "work"
        verifier = tmp / "oracle"
        shutil.copytree(workspace_dir, work)
        for rel, text in candidate.items():
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        shutil.copytree(task_dir / "oracle", verifier)
        env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "PYTHONPATH": str(work), "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            proc = subprocess.run(
                [sys.executable, str(verifier / "check.py")],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_S,
            )
            code = proc.returncode
            verdict = "PASS" if code == 0 else ("FAIL" if code == 1 else "NO_VERDICT")
            tail = (proc.stdout + proc.stderr)[-300:]
        except subprocess.TimeoutExpired:
            verdict, tail = "NO_VERDICT", "timeout"
        return {"verdict": verdict, "tail": tail}


def strong_files(task_dir: Path) -> dict[str, str]:
    base = task_dir / "offline" / "strong"
    return {p.relative_to(base).as_posix(): p.read_text(encoding="utf-8") for p in base.rglob("*.py")}


def cheap_files(task_dir: Path) -> dict[str, str] | None:
    base = task_dir / "offline" / "cheap"
    if not base.exists():
        return None
    return {p.relative_to(base).as_posix(): p.read_text(encoding="utf-8") for p in base.rglob("*.py")}


class _Mutator(ast.NodeTransformer):
    """Aplica a mutação número `target` (contando sítios em ordem) e nada mais."""

    CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
    BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult, ast.Mod: ast.FloorDiv}

    def __init__(self, target: int):
        self.target = target
        self.count = 0
        self.description = ""

    def _hit(self, description: str) -> bool:
        current = self.count
        self.count += 1
        if current == self.target:
            self.description = description
            return True
        return False

    def visit_Compare(self, node):
        self.generic_visit(node)
        new_ops = []
        for op in node.ops:
            if type(op) in self.CMP and self._hit(f"cmp {type(op).__name__}->{self.CMP[type(op)].__name__} L{node.lineno}"):
                new_ops.append(self.CMP[type(op)]())
            else:
                new_ops.append(op)
        node.ops = new_ops
        return node

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if type(node.op) in self.BIN and self._hit(f"bin {type(node.op).__name__}->{self.BIN[type(node.op)].__name__} L{node.lineno}"):
            node.op = self.BIN[type(node.op)]()
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if self._hit(f"bool {type(node.op).__name__} L{node.lineno}"):
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and self._hit(f"remove not L{node.lineno}"):
            return node.operand
        return node

    def visit_Constant(self, node):
        if type(node.value) is int and not isinstance(node.value, bool):
            # Sempre conta os dois sítios (+1 e −1), para a numeração ser idêntica em count_sites e mutate.
            up = self._hit(f"const {node.value}->{node.value + 1} L{node.lineno}")
            down = self._hit(f"const {node.value}->{node.value - 1} L{node.lineno}")
            if up:
                return ast.copy_location(ast.Constant(node.value + 1), node)
            if down:
                return ast.copy_location(ast.Constant(node.value - 1), node)
        return node


def count_sites(source: str) -> int:
    m = _Mutator(target=-1)
    m.visit(ast.parse(source))
    return m.count


def mutate(source: str, target: int) -> tuple[str, str]:
    tree = ast.parse(source)
    m = _Mutator(target)
    tree = m.visit(tree)
    if not m.description:
        raise RuntimeError(f"sítio {target} não aplicado")
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n", m.description


def build_mutants(files: dict[str, str], rng: random.Random) -> list[tuple[str, dict[str, str], str]]:
    """Lista (id, candidato, descrição). Sítios são amostrados com seed fixa até MAX_MUTANTS_PER_TASK."""
    sites = [(rel, i) for rel, src in files.items() for i in range(count_sites(src))]
    rng.shuffle(sites)
    chosen = sites[:MAX_MUTANTS_PER_TASK]
    out = []
    for rel, i in chosen:
        text, desc = mutate(files[rel], i)
        candidate = dict(files)
        candidate[rel] = text
        out.append((f"{rel}#{i}", candidate, f"{rel}: {desc}"))
    return out, len(sites)


def audit_task(task_dir: Path) -> dict:
    task_id = task_dir.name
    workspace = task_dir / "workspace"
    result: dict = {"task": task_id, "tier": task_id.split("-")[0]}
    ref = strong_files(task_dir)

    # A. Sanidade
    stub = run_oracle(task_dir, {}, workspace)["verdict"]
    strong = run_oracle(task_dir, ref, workspace)
    strong_repeat = run_oracle(task_dir, ref, workspace)["verdict"]
    cheap = cheap_files(task_dir)
    cheap_verdict = run_oracle(task_dir, cheap, workspace)["verdict"] if cheap is not None else None
    result["sanity"] = {
        "stub": stub,
        "reference": strong["verdict"],
        "reference_repeat": strong_repeat,
        "cheap": cheap_verdict,
        "reference_tail": strong["tail"] if strong["verdict"] != "PASS" else "",
    }

    if task_id.startswith("negative"):
        result["note"] = "controle negativo: não é auditado por mutação (esperado irresolvível)"
        return result

    # B. Invariância a reescrita: mesma semântica, texto diferente
    rewritten = {rel: "# reescrita de auditoria (sem efeito semântico)\n" + ast.unparse(ast.parse(src)) + "\n" for rel, src in ref.items()}
    result["rewrite_invariance"] = run_oracle(task_dir, rewritten, workspace)["verdict"]

    # C. Mutação
    rng = random.Random(f"{SEED}:{task_id}")
    mutants, total_sites = build_mutants(ref, rng)
    result["mutation"] = {"total_sites": total_sites, "sampled": len(mutants)}

    def evaluate(item):
        mid, cand, desc = item
        verdict = run_oracle(task_dir, cand, workspace)["verdict"]
        return {"id": mid, "desc": desc, "verdict": verdict}

    with ThreadPoolExecutor(max_workers=8) as pool:
        evals = list(pool.map(evaluate, mutants))
    survivors = [e for e in evals if e["verdict"] == "PASS"]
    result["mutation"]["killed"] = sum(1 for e in evals if e["verdict"] != "PASS")
    result["mutation"]["survived"] = len(survivors)
    result["mutation"]["survivors"] = survivors
    return result


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = sorted(p for p in CORPUS.iterdir() if p.is_dir() and (p / "oracle" / "check.py").exists())
    results = []
    for t in tasks:
        r = audit_task(t)
        results.append(r)
        mut = r.get("mutation", {})
        print(
            f"{r['task']:36s} stub={r['sanity']['stub']:8s} ref={r['sanity']['reference']:8s} "
            f"rep={r['sanity']['reference_repeat']:8s} cheap={str(r['sanity']['cheap']):8s} "
            f"reescrita={r.get('rewrite_invariance', '-'):8s} "
            f"mutantes={mut.get('sampled', '-')} mortos={mut.get('killed', '-')} sobreviventes={mut.get('survived', '-')}",
            flush=True,
        )
    (OUT / "audit.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
