"""Port Python de packages/dv-core/src/router/policy.py (ver ladder-core/parity/ts/vendor/policy.ts).

Decisões puras, sem I/O. Cada função espelha uma função TypeScript de mesmo nome. Diferenças de representação:
- JSON `null` no contrato = `None`; campo ausente = chave ausente (tratado como `None` na leitura).
- Verificação `None` = ausência de oráculo (igual a `verification === null` no TS).
- Mensagens de erro são idênticas às do TS: o teste de paridade as compara literalmente.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

Attempt = Mapping[str, Any]
Decision = dict[str, Any]

# Espelha DEFAULT_ESCALATE_ON_STATUSES. Lido em tempo de chamada para que o teste de mutação possa alterá-lo.
DEFAULT_ESCALATE_ON_STATUSES: list[str] = ["fail", "doom_loop", "budget_exceeded"]


def total_spent(history: Sequence[Attempt]) -> float:
    total = 0
    for attempt in history:
        total = total + attempt["spent_lower_bound_usd"]
    return total


def _run(rung: int, role: str, model: Mapping[str, Any], cap_usd: float) -> Decision:
    return {"kind": "run", "rung": rung, "role": role, "model": dict(model), "cap_usd": cap_usd}


def _stop(outcome: str, reason: str) -> Decision:
    return {"kind": "stop", "outcome": outcome, "reason": reason}


def stop_after_verdict(last: Attempt, remaining: float) -> Decision:
    verification = last["verification"]
    if verification is not None and verification["oracle_pass"] is True:
        return _stop("solved", "oráculo aprovou")
    if remaining <= 0:
        return _stop("budget_exhausted", "saldo global esgotado")
    if verification is None:
        return _stop("inconclusive", "tentativa sem oráculo")
    if verification["status"] == "fail":
        return _stop("unsolved", "oráculo reprovou")
    return _stop("inconclusive", f"sem veredito do oráculo ({verification['status']})")


class SingleModelPolicy:
    name = "single_model"

    def __init__(self, model: Mapping[str, Any], global_max_cost_usd: float) -> None:
        self.model = model
        self.global_max_cost_usd = global_max_cost_usd

    def decide(self, history: Sequence[Attempt]) -> Decision:
        if len(history) == 0:
            return _run(0, "executor", self.model, self.global_max_cost_usd)
        return stop_after_verdict(history[-1], self.global_max_cost_usd - total_spent(history))


class ExecutionGuidedLadderPolicy:
    name = "execution_guided_ladder"

    def __init__(
        self,
        rungs: Sequence[Mapping[str, Any]],
        global_max_cost_usd: float,
        escalate_on_statuses: Sequence[str] | None = None,
        start_rung: int | None = None,
    ) -> None:
        if len(rungs) == 0:
            raise ValueError("ladder sem degraus")
        start = 0 if start_rung is None else start_rung
        if not isinstance(start, int) or isinstance(start, bool) or start < 0 or start >= len(rungs):
            raise ValueError(f"startRung {start} fora dos degraus 0..{len(rungs) - 1}")
        self.rungs = rungs
        self.global_max_cost_usd = global_max_cost_usd
        self.escalate_on_statuses = escalate_on_statuses
        self.start_rung = start

    def decide(self, history: Sequence[Attempt]) -> Decision:
        # `is None`, não `or`: lista vazia é significativa (nunca escalar), como `??` no TS.
        escalate = (
            DEFAULT_ESCALATE_ON_STATUSES if self.escalate_on_statuses is None else self.escalate_on_statuses
        )
        spent = total_spent(history)
        if len(history) == 0:
            return self._run_rung(self.start_rung, spent)

        last = history[-1]
        verification = last["verification"]
        if verification is None:
            return _stop("inconclusive", "tentativa sem oráculo")
        if verification["oracle_pass"] is True:
            return _stop("solved", "oráculo aprovou")

        next_rung = last["rung"] + 1
        can_escalate = verification["status"] in escalate and next_rung < len(self.rungs)
        if not can_escalate:
            return stop_after_verdict(last, self.global_max_cost_usd - spent)
        return self._run_rung(next_rung, spent)

    def _run_rung(self, index: int, spent: float) -> Decision:
        if index < 0 or index >= len(self.rungs):
            raise ValueError(f"degrau {index} inexistente")
        rung = self.rungs[index]
        remaining = self.global_max_cost_usd - spent
        if remaining <= 0:
            return _stop("budget_exhausted", "saldo global esgotado")
        cap = min(self.global_max_cost_usd * rung["costShareCap"], remaining)
        return _run(index, f"rung_{index}", rung["model"], cap)


class ArchitectEditorPolicy:
    name = "architect_editor"

    def __init__(
        self,
        architect: Mapping[str, Any],
        editor: Mapping[str, Any],
        global_max_cost_usd: float,
        max_editor_attempts: int,
    ) -> None:
        self.architect = architect
        self.editor = editor
        self.global_max_cost_usd = global_max_cost_usd
        self.max_editor_attempts = max_editor_attempts

    def decide(self, history: Sequence[Attempt]) -> Decision:
        spent = total_spent(history)
        remaining = self.global_max_cost_usd - spent
        if len(history) == 0:
            return _run(0, "architect", self.architect, self.global_max_cost_usd)
        last = history[-1]
        if last["role"] == "architect":
            if remaining <= 0:
                return _stop("budget_exhausted", "saldo global esgotado")
            return _run(1, "editor", self.editor, remaining)
        verification = last["verification"]
        if verification is None:
            return _stop("inconclusive", "editor sem oráculo")
        if verification["oracle_pass"] is True:
            return _stop("solved", "oráculo aprovou")
        editor_attempts = sum(1 for attempt in history if attempt["role"] == "editor")
        if verification["status"] == "fail" and editor_attempts < self.max_editor_attempts and remaining > 0:
            return _run(1, "editor", self.editor, remaining)
        return stop_after_verdict(last, remaining)


def build_policy(spec: Mapping[str, Any]) -> Any:
    """Constrói a política a partir do bloco `policy` do contrato. Espelha build() em run_decide.ts."""
    kind = spec.get("kind")
    if kind == "single":
        return SingleModelPolicy(spec["model"], spec["globalMaxCostUsd"])
    if kind == "ladder":
        return ExecutionGuidedLadderPolicy(
            spec["rungs"],
            spec["globalMaxCostUsd"],
            escalate_on_statuses=spec.get("escalateOnStatuses"),
            start_rung=spec.get("startRung"),
        )
    if kind == "architect_editor":
        return ArchitectEditorPolicy(
            spec["architect"],
            spec["editor"],
            spec["globalMaxCostUsd"],
            spec["maxEditorAttempts"],
        )
    raise ValueError(f"kind desconhecido: {kind}")
