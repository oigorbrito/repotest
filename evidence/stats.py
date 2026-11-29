"""Estatística para avaliações de agentes, seguindo as recomendações externas.

Referências:
- Miller (2024), "Adding Error Bars to Evals", arXiv:2411.00640: erros-padrão, agrupamento pela unidade de
  amostragem (a tarefa, não a execução), comparações pareadas, análise de potência.
- Wilson (1927): intervalo de proporção que não degenera em 0/n e n/n.

Unidade de análise: a TAREFA. Cada tarefa tem uma lista de resultados 0/1 (uma por réplica). Réplicas da mesma
tarefa não são independentes, então um intervalo calculado com n = número de execuções é estreito demais.
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist
from typing import Sequence

Z95 = NormalDist().inv_cdf(0.975)


def wilson_interval(successes: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Intervalo de Wilson para uma proporção. Trata cada observação como independente."""
    if n <= 0:
        raise ValueError("n deve ser positivo")
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        raise ValueError("sem valores")
    idx = q * (len(sorted_values) - 1)
    lo, hi = math.floor(idx), math.ceil(idx)
    frac = idx - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


def clustered_solve_rate(tasks: Sequence[Sequence[int]]) -> float:
    """Taxa de resolução pooled, com cada tarefa pesando igualmente (cada tarefa tem o mesmo número de réplicas)."""
    per_task = [sum(runs) / len(runs) for runs in tasks]
    return sum(per_task) / len(per_task)


def cluster_bootstrap_rate_ci(
    tasks: Sequence[Sequence[int]], resamples: int = 10_000, seed: int = 0
) -> tuple[float, float]:
    """IC 95% percentil para a taxa de resolução, reamostrando TAREFAS (não execuções)."""
    rng = random.Random(seed)
    n = len(tasks)
    means = []
    for _ in range(resamples):
        sample = [tasks[rng.randrange(n)] for _ in range(n)]
        means.append(clustered_solve_rate(sample))
    means.sort()
    return _percentile(means, 0.025), _percentile(means, 0.975)


def paired_cluster_bootstrap_diff(
    treatment: Sequence[Sequence[int]],
    baseline: Sequence[Sequence[int]],
    resamples: int = 10_000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Diferença média (tratamento − baseline) por tarefa, com IC 95% reamostrando tarefas pareadas.

    As listas devem estar na mesma ordem de tarefas. Retorna (diferença, ic_inf, ic_sup).
    """
    if len(treatment) != len(baseline):
        raise ValueError("tratamento e baseline devem ter as mesmas tarefas")
    diffs = [sum(t) / len(t) - sum(b) / len(b) for t, b in zip(treatment, baseline)]
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return sum(diffs) / n, _percentile(means, 0.025), _percentile(means, 0.975)


def exact_sign_test_p(treatment: Sequence[Sequence[int]], baseline: Sequence[Sequence[int]]) -> float:
    """Teste do sinal exato (bicaudal) sobre diferenças por tarefa. Ignora empates."""
    wins = losses = 0
    for t, b in zip(treatment, baseline):
        d = sum(t) / len(t) - sum(b) / len(b)
        if d > 0:
            wins += 1
        elif d < 0:
            losses += 1
    m = wins + losses
    if m == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(m, i) for i in range(k + 1)) / 2**m
    return min(1.0, 2 * tail)


def tasks_needed_for_paired_difference(
    mean_diff: float, sd_diff: float, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Número de tarefas para detectar `mean_diff` com `sd_diff` entre tarefas (aproximação normal, teste pareado).

    n = ((z_{1-α/2} + z_{power}) · sd / mean_diff)²
    """
    if mean_diff == 0:
        raise ValueError("diferença zero não tem poder finito")
    z_a = NormalDist().inv_cdf(1 - alpha / 2)
    z_b = NormalDist().inv_cdf(power)
    return math.ceil(((z_a + z_b) * abs(sd_diff) / abs(mean_diff)) ** 2)


def naive_vs_clustered_ratio(tasks: Sequence[Sequence[int]]) -> float:
    """Razão entre o erro-padrão ingênuo (todas execuções independentes) e o agrupado por tarefa.

    Valor > 1 mede quanto o cálculo ingênuo subestima a incerteza.
    """
    flat = [x for runs in tasks for x in runs]
    n_runs = len(flat)
    p_naive = sum(flat) / n_runs
    se_naive = math.sqrt(p_naive * (1 - p_naive) / n_runs)
    per_task = [sum(r) / len(r) for r in tasks]
    k = len(per_task)
    mean = sum(per_task) / k
    var_between = sum((p - mean) ** 2 for p in per_task) / (k - 1) if k > 1 else 0.0
    se_clustered = math.sqrt(var_between / k)
    if se_clustered == 0:
        return float("inf") if se_naive > 0 else 1.0
    return se_clustered / se_naive
