"""Gerador determinístico de requisições ladder-v1 (mesma seed = mesmas requisições).

Cada caso mistura configurações válidas e inválidas, e históricos aleatórios com trajetórias simuladas
(a política decide, um veredito aleatório é gravado, repete), para cobrir promoções, paradas e orçamento.
"""

from __future__ import annotations

import json
import random
from typing import Any


SEED = 20260628
ALL_STATUSES = ["pass", "fail", "doom_loop", "budget_exceeded", "timeout", "provider_error", "budget_unverifiable"]
MODELS = [
    {"provider": "anthropic", "modelId": "claude-haiku-5-5"},
    {"provider": "anthropic", "modelId": "claude-sonnet-5-5", "reasoningEffort": "high"},
    {"provider": "anthropic", "modelId": "claude-fable-5-2", "reasoningEffort": "xhigh"},
    {"provider": "anthropic", "modelId": "claude-opus-5-5", "reasoningEffort": "low", "tierModelId": "opus"},
]


def _model(rng: random.Random) -> dict[str, Any]:
    return dict(rng.choice(MODELS))


def _verification(rng: random.Random) -> Any:
    if rng.random() < 0.2:
        return None
    return {"oracle_pass": rng.choice([True, False, None]), "status": rng.choice(ALL_STATUSES)}


def _make_policy_spec(rng: random.Random) -> dict[str, Any]:
    kind = rng.choice(["single", "ladder", "ladder", "architect_editor"])
    global_max = round(rng.uniform(0.01, 5.0), 4)
    if kind == "single":
        return {"kind": "single", "model": _model(rng), "globalMaxCostUsd": global_max}
    if kind == "architect_editor":
        return {
            "kind": "architect_editor",
            "architect": _model(rng),
            "editor": _model(rng),
            "globalMaxCostUsd": global_max,
            "maxEditorAttempts": rng.randint(0, 3),
        }
    # Erros de configuração entram com pequena probabilidade: o contrato também precisa de paridade de erro.
    n_rungs = rng.randint(1, 4)
    if rng.random() < 0.02:
        n_rungs = 0
    spec: dict[str, Any] = {
        "kind": "ladder",
        "rungs": [{"model": _model(rng), "costShareCap": round(rng.uniform(0.05, 1.0), 4)} for _ in range(n_rungs)],
        "globalMaxCostUsd": global_max,
    }
    escalate_roll = rng.random()
    if escalate_roll < 0.4:
        pass  # chave ausente: padrão
    elif escalate_roll < 0.5:
        spec["escalateOnStatuses"] = []  # lista vazia: nunca escalar (significativo)
    else:
        spec["escalateOnStatuses"] = rng.sample(ALL_STATUSES, k=rng.randint(1, 4))
    start_roll = rng.random()
    if start_roll < 0.6:
        pass
    elif start_roll < 0.97 and n_rungs > 0:
        spec["startRung"] = rng.randint(0, n_rungs - 1)
    else:
        spec["startRung"] = rng.randint(-1, n_rungs + 1)  # possivelmente inválido de propósito
    return spec


def _rollout(rng: random.Random, spec: dict[str, Any], max_steps: int) -> list[dict[str, Any]]:
    """Simula uma trajetória: a própria política decide, e um veredito aleatório é gravado a cada degrau."""
    try:
        policy = _build(spec)
    except ValueError:
        return []
    history: list[dict[str, Any]] = []
    for _ in range(max_steps):
        decision = policy.decide(history)
        if decision["kind"] == "stop":
            break
        cap = decision["cap_usd"]
        history.append(
            {
                "rung": decision["rung"],
                "role": decision["role"],
                "model": decision["model"],
                "verification": _verification(rng),
                "spent_lower_bound_usd": round(cap * rng.uniform(0.0, 1.0), 6),
            }
        )
    return history


def _build(spec: dict[str, Any]) -> Any:
    from ladder_core.policy import build_policy

    return build_policy(spec)


def _random_history(rng: random.Random, spec: dict[str, Any]) -> list[dict[str, Any]]:
    n = rng.randint(0, 5)
    history = []
    for _ in range(n):
        history.append(
            {
                "rung": rng.randint(0, 4),
                "role": rng.choice(["executor", "architect", "editor", "rung_0", "rung_1"]),
                "model": _model(rng),
                "verification": _verification(rng),
                "spent_lower_bound_usd": round(rng.uniform(0.0, spec.get("globalMaxCostUsd", 1.0)), 6),
            }
        )
    return history


def generate(n_per_kind: int = 800, seed: int = SEED) -> list[dict[str, Any]]:
    """Retorna requisições (dicts). Use `to_jsonl` para serializar."""
    rng = random.Random(seed)
    requests: list[dict[str, Any]] = []
    for _ in range(n_per_kind * 3):
        spec = _make_policy_spec(rng)
        if rng.random() < 0.5:
            history = _rollout(rng, spec, max_steps=rng.randint(1, 6))
        else:
            history = _random_history(rng, spec)
        requests.append({"schema": "ladder-decide-request-v1", "policy": spec, "history": history})
    return requests


def to_jsonl(requests: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests)

