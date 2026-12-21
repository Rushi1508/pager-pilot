"""Summarize results/runs.jsonl: fix success rate and MTTR per fixer and incident. Usage: python harness/report.py [file]"""
import json, sys, statistics as st, collections, pathlib
f = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / "results/runs.jsonl")
rows = [json.loads(l) for l in f.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
g = collections.defaultdict(list)
for r in rows: g[(r["fixer"], r["incident"])].append(r)
print(f"{'fixer':9} {'incident':20} {'n':>3} {'fix%':>5} {'MTTR mean':>10} {'median':>7} {'p90':>6}")
for (fx, inc), rs in sorted(g.items()):
    m = [r["mttr_s"] for r in rs if r["mttr_s"] is not None]
    ok = 100 * len(m) / len(rs)
    q = lambda p: sorted(m)[min(len(m) - 1, int(p * len(m)))] if m else float("nan")
    print(f"{fx:9} {inc:20} {len(rs):>3} {ok:>4.0f}% {st.mean(m) if m else float('nan'):>9.0f}s {st.median(m) if m else float('nan'):>6.0f}s {q(.9):>5.0f}s")
for fx in sorted({k[0] for k in g}):
    rs = [r for (a, _), v in g.items() if a == fx for r in v]; m = [r["mttr_s"] for r in rs if r["mttr_s"] is not None]
    print(f"ALL {fx}: n={len(rs)} fix_rate={100*len(m)/len(rs):.0f}% mean_MTTR={st.mean(m) if m else float('nan'):.0f}s")
