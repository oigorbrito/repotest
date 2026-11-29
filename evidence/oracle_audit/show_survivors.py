"""Mostra, para cada sobrevivente, a linha exata alterada (base = mesmo texto reformatado pelo AST)."""
import ast, json, random, sys
sys.path.insert(0, str(__file__.rsplit('/', 1)[0]))
import audit

def survivor_diffs(task, limit=None):
    R = {r['task']: r for r in json.load(open(audit.OUT / 'audit.json'))}
    tdir = audit.CORPUS / task
    ref = audit.strong_files(tdir)
    base = {rel: ast.unparse(ast.parse(src)) + "\n" for rel, src in ref.items()}
    mutants, _ = audit.build_mutants(ref, random.Random(f"{audit.SEED}:{task}"))
    surv = {s['id'] for s in R[task]['mutation']['survivors']}
    out = []
    for mid, cand, desc in mutants:
        if mid not in surv:
            continue
        rel = mid.split('#')[0]
        a = base[rel].splitlines()
        b = cand[rel].splitlines()
        changed = [(x, y) for x, y in zip(a, b) if x != y]
        x, y = changed[0] if changed else ("", "")
        out.append((mid, desc, x.strip(), y.strip()))
    return out

if __name__ == '__main__':
    for task in sys.argv[1:]:
        print(f"== {task}")
        for mid, desc, x, y in survivor_diffs(task):
            print(f"- {desc}\n    ref: {x}\n    mut: {y}")
