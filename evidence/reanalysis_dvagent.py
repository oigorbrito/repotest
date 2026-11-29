"""Reanálise dos dados publicados em BENCHMARK-REPORT.md do dv-agent com as estatísticas externas.

Fonte dos dados (por tarefa, réplicas 0..2, 1 = resolvida), conforme o relatório:
- Holdout N=3, seção 9: falhas Haiku em frontier-01#2 e frontier-03#2; Sonnet em medium-01#2; roteador sem falhas.
- Frontier 3x3, seção 4.5: single 2/3/1, ladder 3/3/3, architect-editor 3/3/3 (frontier-01, 02, 03).
"""

from stats import (
    cluster_bootstrap_rate_ci,
    exact_sign_test_p,
    naive_vs_clustered_ratio,
    paired_cluster_bootstrap_diff,
    wilson_interval,
)

TASKS_HOLDOUT = [
    "easy-02-log-parser", "easy-04-rle-codec", "frontier-01-ssa-dominator-opt",
    "frontier-03-incremental-type-infer", "hard-02-wal-ledger-replay", "hard-04-crdt-lww-map",
    "medium-01-semver-resolver", "medium-03-topo-build-planner", "medium-05-rate-limiter-sliding",
]


def holdout(failed: dict[str, list[int]]) -> list[list[int]]:
    """Réplicas [0,1,2]; `failed` lista índices de réplica que falharam, por tarefa."""
    out = []
    for t in TASKS_HOLDOUT:
        runs = [1, 1, 1]
        for i in failed.get(t, []):
            runs[i] = 0
        out.append(runs)
    return out


HAIKU = holdout({"frontier-01-ssa-dominator-opt": [2], "frontier-03-incremental-type-infer": [2]})
SONNET = holdout({"medium-01-semver-resolver": [2]})
ROUTER = holdout({})

FRONTIER_TASKS = ["frontier-01", "frontier-02", "frontier-03"]
FRONTIER = {
    "single": [[1, 1, 0], [1, 1, 1], [1, 0, 0]],   # 2/3, 3/3, 1/3
    "ladder": [[1, 1, 1], [1, 1, 1], [1, 1, 1]],
    "architect-editor": [[1, 1, 1], [1, 1, 1], [1, 1, 1]],
}


def fmt(x):
    return f"{100 * x:.1f}%"


def report():
    print("== Holdout N=3 (9 tarefas x 3 réplicas) ==")
    for name, data, reported in [
        ("Haiku single", HAIKU, "25/27 [76,6; 97,9]"),
        ("Sonnet single", SONNET, "26/27 [81,7; 99,3]"),
        ("Roteador", ROUTER, "27/27 [87,5; 100]"),
    ]:
        flat = [x for r in data for x in r]
        k = sum(flat)
        w_lo, w_hi = wilson_interval(k, len(flat))
        c_lo, c_hi = cluster_bootstrap_rate_ci(data, seed=20261124)
        print(f"{name:14s} relatado {reported}")
        print(f"{'':14s} Wilson (runs independentes, n=27): [{fmt(w_lo)}; {fmt(w_hi)}]")
        print(f"{'':14s} Bootstrap agrupado por tarefa:     [{fmt(c_lo)}; {fmt(c_hi)}]")
        print(f"{'':14s} razão EP ingênuo/agrupado: {naive_vs_clustered_ratio(data):.2f}")
    print("Pareado roteador − Sonnet:")
    d, lo, hi = paired_cluster_bootstrap_diff(ROUTER, SONNET, seed=20261124)
    print(f"  diferença {d:+.3f} IC95 [{lo:+.3f}; {hi:+.3f}]  sinal p={exact_sign_test_p(ROUTER, SONNET):.3f}")
    print("Pareado roteador − Haiku:")
    d, lo, hi = paired_cluster_bootstrap_diff(ROUTER, HAIKU, seed=20261124)
    print(f"  diferença {d:+.3f} IC95 [{lo:+.3f}; {hi:+.3f}]  sinal p={exact_sign_test_p(ROUTER, HAIKU):.3f}")

    print("\n== Frontier 3x3 (3 tarefas) ==")
    for name, data in FRONTIER.items():
        flat = [x for r in data for x in r]
        w_lo, w_hi = wilson_interval(sum(flat), len(flat))
        c_lo, c_hi = cluster_bootstrap_rate_ci(data, seed=20261124)
        print(f"{name:17s} Wilson(n=9) [{fmt(w_lo)}; {fmt(w_hi)}]  agrupado(3 tarefas) [{fmt(c_lo)}; {fmt(c_hi)}]")
    d, lo, hi = paired_cluster_bootstrap_diff(FRONTIER["ladder"], FRONTIER["single"], seed=20261124)
    print(f"ladder − single: diferença {d:+.3f} IC95 [{lo:+.3f}; {hi:+.3f}]  sinal p={exact_sign_test_p(FRONTIER['ladder'], FRONTIER['single']):.3f}")


if __name__ == "__main__":
    report()
