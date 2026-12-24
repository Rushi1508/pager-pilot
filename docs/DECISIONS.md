# Decisions log

## Made by default (override any time)
- Demo app: tiny custom Python app (web -> cart -> payments), not Online Boutique. Reason: RAM.
- Fix style: direct kubectl via allowlisted MCP tools. Argo CD/GitOps moves to Phase 5.
- k3s pinned to v1.31.5 (v1.35 default would not start on this Docker Desktop/WSL2). No k3d load balancer.
- kubectl uses a dedicated kubeconfig: `$env:KUBECONFIG = (k3d kubeconfig write autosre)`. Global kubeconfig untouched.

## Open (need user)
- Phase 5 RAM budget: free RAM is ~2 GB with cluster + Ollama running. Temporal+Argo CD+n8n need ~1.5-2.5 GB more. Options: (a) add one at a time and shrink Prometheus/Grafana, (b) skip Argo CD (GitOps) and do Temporal+n8n only, (c) stop here. Default if no answer: (b).

## Environment limits found (Docker Desktop WSL2 kernel)
- Chaos Mesh NetworkChaos (tc/netem) fails: "unable to set tcs". StressChaos fails: cgroup v1 manager error. HTTP/IO chaos untested.
- Using only PodChaos (pod-kill, pod-failure) + 5 kubectl-injected faults = 7 incidents. container-kill dropped (self-heals in <3s, never breaches health).
- Chaos incident "fix" = restart the affected deployment (not deleting the experiment) so the baseline is a fair comparison.
- To get network/CPU chaos later: run k3d on a real Linux VM/WSL distro with netem + cgroup v2 support, or use Kaggle/Colab-free VM (offline only).

## Phase 5 (decided by user: option b)
- Temporal + n8n only, no Argo CD. Both run on the HOST to keep the k3d cluster lean:
  - Temporal dev server: `temporal server start-dev --headless --db-filename results\temporal.db` (SQLite). Worker: `python -m autosre.workflow`. Demo: `python scripts/demo_temporal.py <incident-id>`.
  - n8n: `docker run -d --name autosre-n8n --memory 768m -p 5678:5678 -v autosre-n8n-data:/home/node/.n8n -e NODE_OPTIONS=--max-old-space-size=512 n8nio/n8n`; workflow in n8n/incident-notify.json (webhook POST /webhook/autosre-incident). Import needs `MSYS_NO_PATHCONV=1` under Git Bash.
- Verified: Temporal workflow handled `scaled-to-zero` end to end (agent fix + n8n notify), 163 s.

## 2026-12-20 (AFK session)
- Fine-tune data: agent logs don't store the evidence text, so `scripts/collect_dataset.py` re-injects each incident and captures evidence (no LLM). Written, NOT run (it shares the cluster with evals; run after round 2 finishes). ORACLE map aligned to catalog fix_ref (bad-image->payments rollback, scaled-to-zero->cart, pod-kill->restart payments, pod-failure->restart cart); verify chaos targets before running.
- Round 2 finished; headline = v3.1 (100%, 168 s). Next AFK item: collect_dataset.py (cluster idle now).
- Wrote scripts/finetune_kaggle.py (untested; needs Kaggle GPU). Base default Qwen3-1.7B, 4-bit QLoRA, 3 epochs. Only 42 examples: expect it to fit the 7 incident patterns; real value is latency (smaller model), judged by round-3 eval.
- 13:08 collect crashed at 37/42 (kubectl timeout, likely laptop sleep); relaunched --repeat 1 (+7 => 44 rows).
- 13:23 Dataset ready: results/finetune.jsonl, 44 rows, all valid (SYMPTOMS present, JSON parses). Actions: set_config:web 14 (bad-config + slow-latency), memory:cart 6, rollback:payments 6, scale:cart 6, restart:payments 6, restart:cart 6.
- **NEEDS REVIEW before training**: chaos-pod-kill is labelled `restart_deployment payments`, but the agent's SYSTEM rule and round-1/2 behaviour treat it as "self-healed -> none" (agent got 100%). Evidence is captured 40 s after injection, so the pod has usually recovered. Labelling it "restart" would teach unnecessary restarts. Recommended: relabel chaos-pod-kill rows to `none` (edit ORACLE, or rewrite those 6 rows) before upload. DONE 13:25: 6 rows relabelled to `none` (raw copy kept in results/finetune-raw.jsonl).
- 13:40 Round 3 started: AUTOSRE_SETTLE=15 (was 40), keep_alive 30m, 21 agent runs (3x7). Round 2 archived to runs-round2.jsonl; round-3 rows = runs.jsonl rows 71+ (split before report). Risk: shorter settle may misread metrics windows (1m rate) and lower accuracy; compare to round 2.
- 15:10 Round 3 finding: first slow-latency run FAILED with SETTLE=15. Cause: evidence still contained the previous run's bad-config 500s (error_logs window 2 min, metric windows 1 min), so the model chose set_config ERROR_RATE twice (no-op) instead of LATENCY_MS. Short settle exposes stale evidence from the prior incident, not a model problem. Candidate fix (not applied): make harness reset() wait ~60-120 s for metrics/logs to clear before injecting, or shorten error_logs window to 1 min; then keep SETTLE=15-20. Decide after full round 3 numbers.
- 15:45 Round 3 done: 19/21, 130 s. Added AUTOSRE_CLEAR pause to harness/run.py (default 0). Launched round 4: slow-latency x3, SETTLE=15, CLEAR=90.
- 16:05 Round 4 slow-latency 3/3 with CLEAR=90. Launched round 5: full 7x3, SETTLE=15 CLEAR=90 (rows 95-115).
- 16:36 Round 5 run 4 (bad-image) FAILED: model saw `ErrImageNeverPull`/Pending (not in SYSTEM rule, which names ImagePullBackOff/ErrImagePull), chose restart_deployment twice, no rollback. Planned v3.2 after round 5 (not mid-round): add ErrImageNeverPull to the rollback rule in agent.SYSTEM and to the symptoms() image-pull detection; also a guard that after a failed restart with image-pull symptoms the 2nd attempt must be rollback. Then rerun bad-image x5.
- 17:45 Round 5 done: 19/21, 124 s (both failures bad-image/ErrImageNeverPull). Applied v3.2 (scratch-v32.py): tools.symptoms() IMAGE PULL FAILURE flag + prompt rule. Launched round 6: bad-image x5 (rows 116-120), SETTLE=15 CLEAR=90, log results/round6.log. If 5/5, the headline config = v3.2 + SETTLE=15 + CLEAR=90; then run a final full 7x5 for the headline table.
- 18:15 Round 6 5/5 (bad-image, v3.2). Launched round 7: full 7x5 headline run (rows 121-155), v3.2 + SETTLE=15 + CLEAR=90, log results/round7.log. Pre-round-7 copy: results/runs-pre-round7.jsonl.
- 20:30 Round 7 (headline) 35/35, mean 134 s, median 122 s. No failed rows. Finding: v3.2 IMAGE PULL FAILURE flag misfires on chaos-pod-failure (chaos injects a bogus image -> ErrImageNeverPull): 4/5 runs did rollback cart (worked, wrong semantics), 1/5 did restart web twice (546 s). Candidate v3.3: only raise the flag if the deployment's *spec* image differs from its previous revision (true bad rollout), not for chaos-patched pods. Not applied; would need another full round, user may prefer to stop here and treat R7 as the headline with this caveat.

## 2026-12-21 v3.3
Image-pull flag in tools.symptoms() now skips pods whose container image differs from the deployment spec image (chaos pod-failure swaps the image; real bad rollouts change the spec). Pending verification: chaos-pod-failure x5 + bad-image x5.

## 2026-12-21 v3.3 verified
chaos-pod-failure x5: 5/5 fixed, MTTR 209-267 s (mean ~233 s); agent now often picks restart instead of the wrong rollback. bad-image x5: 5/5 fixed via rollback, mean 149 s (no regression). Rows 156-165 of results/runs.jsonl. Round-7 chaos-pod-failure for comparison: r7 chaos-pod-failure mean 277 5. No user decision needed.

## 2026-12-21 v3.4 (smaller prompt)
agent.gather(): evidence cap 6000 -> 3500 chars, error logs capped at 1200, configmap moved before metrics/logs so truncation drops logs first, previous-attempt log appended AFTER the cap (before, it was at the end and could be cut). Eval: 1 run per incident (7 runs), compare MTTR/LLM time vs round 7. Keep only if still 7/7 fixed.

## 2026-12-21 v3.4 result: REVERTED
Smaller prompt (3500/1200 caps): 7/7 fixed but mean MTTR 160 s (151,184,193,142,120,117,213) vs round 7 ~134 s; no speedup (1 run each, noisy). Reverted caps to 6000 / full logs; kept only the fix that appends previous-attempt log after the cap. Prompt size is not the bottleneck; remaining latency is LLM generation + settle/verify. Real lever left: the fine-tune (user-only, Kaggle) or a smaller model. No decision needed.

## 2026-12-21 fine-tuned model eval
Kaggle LoRA (Qwen3-1.7B, 44 rows, 3 epochs, val loss 2.03->1.37) merged + GGUF q8_0 -> ollama model autosre-sre (results/Modelfile, uses qwen3:4b template). Eval 1 run/incident with AUTOSRE_MODEL=autosre-sre; rows 173+ of results/runs.jsonl.

## 2026-12-21 fine-tune v1 result + v2
v1 (1.7B, full-sequence loss, ~15 steps) collapsed to set_config ERROR_RATE=0: 5/7 fixed, failed oom-low-limit + scaled-to-zero. v2 script: Qwen3-4B base, completion-only loss, 8 epochs, enable_thinking=False prompt format, held-out accuracy check, Q4_K_M GGUF (smaller download). Also collecting +28 rows (collect_dataset.py --repeat 4, results/collect3.log); upload the final finetune.jsonl before training.

## 2026-12-23 fine-tune v2 result (autosre-sre, Qwen3-4B LoRA, 72 rows, 8 epochs)
Kaggle: held-out action accuracy 11/11 (v1: 5/7); GGUF Q4_K_M 2.4 GB -> ollama `autosre-sre`. Live eval, 1 run/incident, AUTOSRE_SETTLE=15 AUTOSRE_CLEAR=90: **7/7 fixed, mean MTTR 137 s** (headline qwen3:4b base, 35/35, 134 s). Per incident (s, vs round 7 mean): bad-config 132 (121), slow-latency 130 (126), oom-low-limit 143 (137), bad-image 133 (127), scaled-to-zero 127 (85), chaos-pod-kill 84 (67), chaos-pod-failure 211 (277, which had a 546 s outlier). Rows 180-186 of results/runs.jsonl (fixer=agent, same as base-model rows; identify by position).
Conclusion: fine-tuning fixed v1's collapse and matches base-model accuracy, but did NOT cut latency (137 vs 134 s). The 4B fine-tune is the same size as the base, so per-call CPU time is unchanged; MTTR is dominated by settle window + inference + verification. n=1 per incident, so no claim of a difference either way. Latency would need a smaller model (v1 1.7B was fast but inaccurate) or fewer LLM calls.

## 2026-12-23 fine-tune 1.7B result (Qwen3-1.7B LoRA, 72 rows, completion-only loss, 8 epochs; ollama `autosre-sre-1b`)
Kaggle held-out action accuracy 11/11; GGUF Q4_K_M 1.1 GB. Live eval, 2 runs/incident (n=14), SETTLE=15 CLEAR=90: **14/14 fixed**. Mean MTTR per incident (s; 4B fine-tune v2 n=1 / base round 7 n=5): bad-config 111 (132 / 121), bad-image 110 (133 / 127), oom-low-limit 116 (143 / 137), slow-latency 99 (130 / 126), scaled-to-zero 51 (127 / 85), chaos-pod-kill 56 (84 / 67), chaos-pod-failure 190 and **1857** (211 / 277).
Overall mean of the 13 normal runs: **98 s (median 105 s) vs headline 134 s (~27% lower)**. The 14-run mean (224 s) is distorted by one outlier: the 2nd chaos-pod-failure run (injected 22:13:29) logged MTTR 1857 s. The scheduled monitoring wakeups were also skipped between ~22:07 and ~22:43, which points to the laptop sleeping mid-run (wall-clock MTTR); NOT verified. The agent log for that run shows restart cart, then restart payments (2 attempts), so a genuinely slow run is also possible. Re-run chaos-pod-failure x5 with the laptop awake before claiming anything about that incident.
Conclusion: the smaller fine-tuned model keeps 100% fix rate (this n=14) and cuts MTTR roughly 27% overall (every incident type faster except the chaos-pod-failure outlier) incident types, in line with the latency goal. Caveats: n=2 per incident, base headline is n=5, and the fine-tune data comes from the same 7 incidents (in-distribution), so this is not evidence of generalisation. Rows 187-200 of results/runs.jsonl (fixer=agent).

## 2026-12-24 round 9: 1.7B fine-tune full 7x5
35/35 fixed, all on attempt 1, mean MTTR 112 s (median 118 s) vs round 7 base 134 s (-16%); chaos-pod-failure x5 pre-check 5/5, 189-210 s, so the 1857 s outlier was most likely laptop sleep. Details and caveats (v3.2 vs v3.3 code, in-distribution data) in RESULTS.md. Rows 201-205 pre-check, 206-240 round. Headline candidate: 1.7B fine-tune; round 7 stays as the base-model row. README not yet updated; nothing pushed.

## 2026-12-24 Temporal-wired harness + Grafana refresh (autonomous, user AFK)
Added `--fixer temporal` to harness/run.py: after detection it starts the `IncidentResponse` workflow (agent activity + n8n notify) and the harness measures recovery as before. Round 10: 7/7 fixed, mean 124 s (1.7B model, n=1), see RESULTS.md. Grafana dashboard refreshed with round 9 data. Decision: did NOT start the generalisation experiment (needs new incident types, new training data and a Kaggle run that only the user can do); left as a NEXT item. Did not push (user AFK); local commit only.
