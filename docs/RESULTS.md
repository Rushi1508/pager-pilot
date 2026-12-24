# Results (eval round 1, agent v3, qwen3:4b CPU, 7 incidents x 5 repeats)

| Fixer | Runs | Fix success | Mean MTTR |
|---|---|---|---|
| baseline (scripted reference fix, oracle) | 35 | 100% | 36 s |
| agent v3 (LangGraph + qwen3:4b) | 35 | 89% (31/35) | 163 s |

Per incident (agent): bad-config 100%, scaled-to-zero 100%, slow-latency 100%, chaos-pod-kill 100% (correctly does nothing), bad-image 80%, chaos-pod-failure 80%, oom-low-limit 60%.

Notes
- The baseline is an oracle that already knows each incident's fix, so it is an upper bound, not a naive tool. The agent's MTTR is dominated by a deliberate 40 s settle window + CPU LLM inference (~60-100 s/call) + verification.
- Failures: model picked `restart_deployment` instead of `rollback`/`set_memory_limit`; a restart creates a new revision with the same bad image, which made a later naive rollback a no-op.
- v3.1 (not yet evaluated): rollback skips same-image revisions; OOMKilled symptom flag with explicit fix hint.
- MTTR measured as inject -> health stable for 20 s (pods rolled out, 5xx < 5%, web p95 < 300 ms). Prometheus 1 m rate windows add ~20-30 s to every number.
- Raw rows: results/runs.jsonl. Reproduce: harness/run.py then harness/report.py.

# Eval round 2 (agent v3.1, qwen3:4b CPU, 7 incidents x 5 repeats)

| Fixer | Runs | Fix success | Mean MTTR |
|---|---|---|---|
| baseline (oracle) | 35 | 100% | 36 s |
| agent v3.1 | 35 | 100% (35/35) | 168 s |
| (round 1) agent v3 | 35 | 89% (31/35) | 163 s |

Per incident, agent v3.1 mean MTTR vs oracle: bad-config 170 vs 25 s, bad-image 165 vs 23, chaos-pod-failure 246 vs 105, chaos-pod-kill 96 vs 25, oom-low-limit 171 vs 23, scaled-to-zero 139 vs 24, slow-latency 190 vs 27 (p90 309 s: one slow run).

Notes
- v3.1 fixes (same-image-skip rollback, OOMKilled hint) took bad-image and oom-low-limit from 80%/60% to 100%. Accuracy is now saturated, so the remaining gap is latency (~132 s over oracle: 40 s settle + CPU LLM inference + verification).
- Rows: results/runs.jsonl (round 1 archived in runs-round1.jsonl).

# Eval round 3 (agent v3.1 + AUTOSRE_SETTLE=15, keep_alive 30m; 7 incidents x 3 repeats)

| Incident | R2 fixed | R2 MTTR | R3 fixed | R3 MTTR |
|---|---|---|---|---|
| bad-config-errors | 5/5 | 170 s | 3/3 | 142 s |
| bad-image | 5/5 | 165 s | 3/3 | 129 s |
| chaos-pod-failure | 5/5 | 246 s | 3/3 | 214 s |
| chaos-pod-kill | 5/5 | 96 s | 3/3 | 75 s |
| oom-low-limit | 5/5 | 171 s | 3/3 | 141 s |
| scaled-to-zero | 5/5 | 139 s | 3/3 | 80 s |
| slow-latency | 5/5 | 190 s | **1/3** | 124 s |
| ALL | 35/35 (100%) | 168 s | 19/21 (90%) | 130 s |

- MTTR fell about 23% (168 -> 130 s) with the settle window cut from 40 s to 15 s.
- Both slow-latency failures ran right after bad-config-errors. The previous incident's 500s were still in the 1-2 min log/metric windows, so the model saw stale errors and set ERROR_RATE (no-op) instead of LATENCY_MS. This is a harness artefact (back-to-back incidents), not a short-settle model weakness; a real on-call would not see another incident's residue.
- Fix applied to the harness: optional AUTOSRE_CLEAR pause after reset (before injection, so MTTR is unaffected). Round 4 (slow-latency x3, SETTLE=15, CLEAR=90) tests this.

## Round 4 (slow-latency x3, SETTLE=15, CLEAR=90)
3/3 fixed, MTTR 115 / 117 / 128 s (mean 120 s; round 2 was 190 s). Draining the previous incident's residue before injection fixes the round 3 slow-latency failures. Round 5 (full 7x3, same config) confirms.

# Eval round 5 (agent v3.1, SETTLE=15, CLEAR=90; 7 incidents x 3 repeats)

| Incident | R2 fixed | R2 MTTR | R5 fixed | R5 MTTR |
|---|---|---|---|---|
| bad-config-errors | 5/5 | 170 s | 3/3 | 129 s |
| bad-image | 5/5 | 165 s | **1/3** | 121 s |
| chaos-pod-failure | 5/5 | 246 s | 3/3 | 212 s |
| chaos-pod-kill | 5/5 | 96 s | 3/3 | 61 s |
| oom-low-limit | 5/5 | 171 s | 3/3 | 135 s |
| scaled-to-zero | 5/5 | 139 s | 3/3 | 89 s |
| slow-latency | 5/5 | 190 s | 3/3 | 115 s |
| ALL | 35/35 (100%) | 168 s | 19/21 (90%) | 124 s |

- Mean MTTR 168 -> 124 s (-26%). The CLEAR=90 pause fixed slow-latency (3/3).
- bad-image failed 2/3: with the shorter settle the pod is seen as `ErrImageNeverPull`/Pending, a state the prompt rule did not name, so the model restarted instead of rolling back. Fixed in v3.2 (image-pull symptom flag + prompt rule), tested in round 6.

## Round 6 (agent v3.2, bad-image x5, SETTLE=15, CLEAR=90)
5/5 fixed, MTTR 131 / 119 / 118 / 119 / 119 s (mean 121 s; round 2: 165 s). All five took the rollback on attempt 1 via the new IMAGE PULL FAILURE flag.

# Round 7 (HEADLINE): agent v3.2, AUTOSRE_SETTLE=15, AUTOSRE_CLEAR=90, 7 incidents x 5 repeats (35 runs)

| Incident | Oracle | R2 fixed | R2 mean | R7 fixed | R7 mean | R7 median | R7 p90 |
|---|---|---|---|---|---|---|---|
| bad-config-errors | 25 s | 5/5 | 170 s | 5/5 | 121 s | 118 s | 132 s |
| bad-image | 23 s | 5/5 | 165 s | 5/5 | 127 s | 122 s | 136 s |
| chaos-pod-failure | 105 s | 5/5 | 246 s | 5/5 | 277 s | 222 s | 546 s |
| chaos-pod-kill | 25 s | 5/5 | 96 s | 5/5 | 67 s | 71 s | 75 s |
| oom-low-limit | 23 s | 5/5 | 171 s | 5/5 | 137 s | 132 s | 150 s |
| scaled-to-zero | 24 s | 5/5 | 139 s | 5/5 | 85 s | 66 s | 122 s |
| slow-latency | 27 s | 5/5 | 190 s | 5/5 | 126 s | 133 s | 141 s |
| ALL | 36 s | 35/35 | 168 s | **35/35 (100%)** | **134 s** | 122 s | 197 s |

- 100% fixed, mean MTTR 168 -> 134 s (-20%) vs round 2; median 122 s. The oracle stays at 36 s (3.7x faster; it needs no LLM or settle window).
- Caveat, chaos-pod-failure: PodChaos pod-failure swaps the pod image for a bogus one, so the v3.2 IMAGE PULL FAILURE flag fires. In 4/5 runs the agent chose `rollback_deployment cart` (recovered in ~200-220 s, but the intended fix is `restart cart`; rollback worked because the chaos only patches the live pod). 1/5 took the restart route on `web` twice (546 s). So the 5/5 here is partly "right result, wrong reason"; the flag should check the deployment's own spec image vs a pod's, or exclude chaos-managed pods.
- Round 7 mean for chaos-pod-failure (277 s) is worse than round 2 (246 s) for this reason and one 546 s outlier.
- Config for reproduction: `AUTOSRE_SETTLE=15 AUTOSRE_CLEAR=90 python harness/run.py --fixer agent --repeat 5` (KUBECONFIG set). Rows 121-155 of results/runs.jsonl.

# Round 9: fine-tuned Qwen3-1.7B (`autosre-sre-1b`), agent v3.3, SETTLE=15, CLEAR=90, 7 incidents x 5 repeats (35 runs)

| Incident | R7 base 4B mean | R9 1.7B fixed | R9 1.7B mean | R9 values (s) |
|---|---|---|---|---|
| bad-config-errors | 121 s | 5/5 | 114 s | 125 123 106 118 100 |
| bad-image | 127 s | 5/5 | 119 s | 123 123 117 118 112 |
| chaos-pod-failure | 277 s | 5/5 | 199 s | 195 196 210 197 196 |
| chaos-pod-kill | 67 s | 5/5 | 56 s | 63 55 50 54 56 |
| oom-low-limit | 137 s | 5/5 | 126 s | 127 131 120 118 132 |
| scaled-to-zero | 85 s | 5/5 | 56 s | 60 61 58 51 52 |
| slow-latency | 126 s | 5/5 | 113 s | 116 120 107 121 102 |
| ALL | 134 s | **35/35 (100%)** | **112 s** | median 118 s, max 210 s |

- 35/35 fixed, every run on attempt 1. Mean MTTR 134 -> 112 s (-16%). Every incident is faster than round 7.
- The 1857 s outlier from the earlier n=2 eval did not recur (chaos-pod-failure x5 run first: 189-210 s, mean 196 s), so it was almost certainly laptop sleep (not directly verified).
- Caveats: round 7 used agent v3.2, round 9 uses v3.3 (the chaos-pod-failure gap is partly the v3.3 fix, not only the model). The fine-tune data comes from these same 7 incidents (in-distribution), so this says nothing about generalisation. Excluding chaos-pod-failure the gain is smaller (about 10%) and the run-to-run spread is tight.
- Rows 206-240 of results/runs.jsonl (rows 201-205 = the chaos-pod-failure x5 pre-check). Config: `AUTOSRE_MODEL=autosre-sre-1b AUTOSRE_SETTLE=15 AUTOSRE_CLEAR=90 python harness/run.py --fixer agent --repeat 5`.

# Round 10: Temporal-wired harness (`--fixer temporal`), 1.7B fine-tune, agent v3.3, SETTLE=15, CLEAR=90, 7 incidents x 1

Each incident goes harness -> Temporal workflow `IncidentResponse` -> `respond` activity (the same agent) -> `notify` activity (n8n webhook).

| Incident | Fixed | MTTR | Action |
|---|---|---|---|
| bad-config-errors | yes | 121 s | set_config |
| slow-latency | yes | 121 s | set_config |
| oom-low-limit | yes | 136 s | set_memory_limit |
| bad-image | yes | 131 s | rollback_deployment |
| scaled-to-zero | yes | 73 s | scale_deployment |
| chaos-pod-kill | yes | 77 s | restart_deployment |
| chaos-pod-failure | yes | 213 s | restart_deployment |
| ALL | **7/7** | mean 124 s | all on attempt 1 |

- The durable path matches the direct agent path (round 9: 112 s mean, 7/7). The extra ~12 s is within the n=1 noise and the extra activity/health-wait step; no claim of a difference.
- Row 241 of results/runs.jsonl is an earlier smoke test (scaled-to-zero, 83 s); rows 242-248 are this round. Fixer name is `temporal`, so the Grafana dashboard (agent/baseline only) ignores them.
- Requires `temporal server start-dev`, `python -m autosre.workflow` (with AUTOSRE_MODEL/SETTLE set in the worker's env, since the agent runs inside the worker) and the n8n container. Then `python harness/run.py --fixer temporal --repeat 1`.
