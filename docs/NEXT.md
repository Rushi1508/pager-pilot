# Handoff (written 2026-12-20 ~00:30)

## State (laptop shut down at ~00:40 on 2026-12-20; everything stopped cleanly)
- Cluster `autosre` was STOPPED (not deleted). Shop app was reset to a healthy state first.
- Eval round 2 (agent v3.1) was stopped at a run boundary: 23/35 agent runs, 100% fixed, mean MTTR 170 s (round 1: 89%, 163 s). Rows are in results/runs.jsonl (35 baseline + 23 agent). Round 1 archived in results/runs-round1.jsonl.
- Stopped: n8n container `autosre-n8n`, Temporal dev server + worker, `ollama serve`.

## Bring everything back (PowerShell, in this order)
1. Start Docker Desktop and wait until `docker info` works.
2. `k3d cluster start autosre`; then `$env:KUBECONFIG = (k3d kubeconfig write autosre)`; `kubectl -n shop get pods` (all Running; takes ~1-2 min).
3. `Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList serve -WindowStyle Hidden`
4. (only for Temporal/n8n demos) `docker start autosre-n8n`; `temporal server start-dev --headless --db-filename D:\AutoSRE\results\temporal.db`; `.venv\Scripts\python.exe -m autosre.workflow`. Keep them OFF during evals (RAM).

## Round 2 DONE (2026-12-20 12:03)
35/35 fixed, mean MTTR 168 s (oracle 36 s). Table in docs/RESULTS.md. Cluster, Ollama still running; evals idle.

## DONE 2026-12-20 20:30: headline = Round 7 (docs/RESULTS.md)
Agent v3.2 + AUTOSRE_SETTLE=15 + AUTOSRE_CLEAR=90: 35/35 fixed, mean MTTR 134 s (median 122 s; oracle 36 s; round 2 168 s). Cluster, Ollama still running; nothing in flight.
Known caveat: IMAGE PULL flag misfires on chaos-pod-failure (see DECISIONS.md 20:30); optional v3.3 fix.
User-only: upload results/finetune.jsonl to Kaggle and run scripts/finetune_kaggle.py (fine-tune goal = cut LLM latency).

## Next ideas (no decision needed)
- v3.3: make the image-pull flag compare deployment spec image vs previous revision (avoid chaos misfire), rerun chaos-pod-failure x5 + bad-image x5.
- Smaller prompt (evidence capped at 6000 chars; trim error logs/events) to cut LLM time.
- DATASET READY (13:23): results/finetune.jsonl, 44 rows. scripts/finetune_kaggle.py written (untested). chaos-pod-kill label already fixed (DECISIONS.md). Upload to Kaggle and run the script (needs the user's Kaggle account). Accuracy is saturated, so the fine-tune/MTTR goal is latency.
- Offline fine-tune (Phase 4): build a diagnosis dataset from results/*.jsonl agent logs + oracle fixes, LoRA qwen3:4b (or 1.7B) on Kaggle free GPU, evaluate the same 7 incidents. Goal: cut LLM latency (MTTR 163 s vs 36 s oracle) and fix errors.
- Cut MTTR: shorten the 40 s settle window, smaller prompt, `keep_alive` on the model, 0 s verify polling.
- Wire the harness through the Temporal workflow (scripts/demo_temporal.py already works for one incident).
- Grafana dashboard for MTTR (data in results/runs.jsonl; Grafana login admin/autosre).

## Open decisions for the user
- None blocking. Optional: should round 2 be the headline result, or also run a round with a tiny fine-tuned model?

## 2026-12-21: v3.3 DONE and verified (see DECISIONS.md). Repo: https://github.com/Rushi1508/pager-pilot (public). Next autonomous item: smaller prompt to cut LLM time.

## 2026-12-21 evening: v3.4 smaller prompt tried and reverted (DECISIONS.md). Nothing in flight. Remaining ideas: Grafana MTTR dashboard (no decision needed), Temporal-wired harness. User-only: Kaggle fine-tune.

## HANDOFF 2026-12-23 (read this first in the new session)
- Repo: https://github.com/Rushi1508/pager-pilot (public). Headline stays round 7 (agent v3.3, qwen3:4b): 35/35, mean MTTR ~134 s. v3.3 verified; v3.4 smaller prompt reverted.
- Fine-tune v1 (Qwen3-1.7B, ollama model `autosre-sre`, results/autosre-sre.gguf): 5/7, collapsed to set_config ERROR_RATE=0 (failed oom-low-limit, scaled-to-zero). Logged in DECISIONS.md.
- Fine-tune v2 READY: scripts/finetune_kaggle.py rewritten (4B base, completion-only loss, 8 epochs, held-out accuracy printout, Q4_K_M GGUF). Dataset now 72 rows in results/finetune.jsonl (collection done).
- NEXT (user + me): 1) user uploads results/finetune.jsonl as NEW VERSION of Kaggle dataset `autosre-finetune` (notebook path /kaggle/input/datasets/<kaggle-user>/autosre-finetune/); 2) Kaggle notebook GPU T4 x2, Internet On; run CELL 1, CELL 2 of the script; read HELD-OUT ACTION ACCURACY; 3) only if good, run CELL 3, download autosre-sre.gguf (browser download is flaky; retry later or use Quick Save -> Output tab); 4) `ollama create autosre-sre -f results/Modelfile` (Modelfile FROM line points at results/autosre-sre.gguf), then eval: AUTOSRE_MODEL=autosre-sre AUTOSRE_SETTLE=15 AUTOSRE_CLEAR=90 python harness/run.py --fixer agent --repeat 1 (cluster needs KUBECONFIG set; ollama serve running).
- Other no-decision items: Grafana MTTR dashboard, Temporal-wired harness. Nothing is running now. Uncommitted: none after this push.

## 2026-12-23 20:30: fine-tune v2 DONE (see DECISIONS.md)
7/7 fixed, mean MTTR 137 s vs headline 134 s: accuracy matches base, latency not improved (same 4B size). Headline stays round 7. Nothing in flight; cluster, Ollama and the Grafana port-forward are still running. Kaggle session stopped; GGUFs in results/ (v1 backed up as autosre-sre-v1.gguf, gitignored). Remaining ideas: Temporal-wired harness; try a 1.7B/2B base with the 72-row data for latency; refresh Grafana dashboard (python scripts/grafana_dashboard.py).

## 2026-12-23 21:00 (user AFK; rules: do NOT push, only touch D:\AutoSRE)
Fine-tune 1.7B (Qwen3-1.7B, 72 rows, completion-only loss): held-out 11/11; GGUF built on Kaggle (1.1 GB). Kaggle commit "Version #3" of notebook50ccef67fd produces it. BLOCKED on getting the GGUF: the Kaggle CLI token lives outside D:\AutoSRE, so I did not use it. When the user is back: either (a) browser-download autosre-sre.gguf from the notebook Output tab into results\autosre-sre-1b.gguf, or (b) run `python -m kaggle kernels output rushiparikh1508/notebook50ccef67fd -p results/kaggle-out-1b` (token in ~/.kaggle/access_token.txt via KAGGLE_API_TOKEN), then copy to results\autosre-sre-1b.gguf. Then run `powershell -File scripts\run_1b_eval.ps1` (registers the model, 2 runs/incident eval; compare to v2 4B 137 s and headline 134 s). Remember to stop any Kaggle Interactive Session.

## 2026-12-23 22:50: 1.7B fine-tune eval DONE (see DECISIONS.md)
14/14 fixed; 13 normal runs mean 98 s (~27% lower) vs headline 134 s; one chaos-pod-failure run logged 1857 s (probable laptop sleep, unverified). Next (no decision needed): rerun chaos-pod-failure x5 with `autosre-sre-1b` (laptop awake, no sleep) to confirm; then, if it holds, consider a full 7x5 round to make the 1.7B model the headline. All pushed (6eacdd6).

## HANDOFF 2026-12-23 end of day (read this first tomorrow)
- STOPPED: k3d cluster `autosre` (stopped, not deleted), Ollama, Grafana port-forward. Nothing in flight. Everything is committed and pushed.
- Headline still round 7 (base qwen3:4b, 35/35, 134 s). Fine-tunes: v1 1.7B 5/7 (bad recipe); v2 4B 7/7, 137 s (no latency gain); v3 = 1.7B with the v2 recipe: held-out 11/11, live 14/14 fixed, 13 normal runs mean 98 s (~27% lower), plus one chaos-pod-failure run at 1857 s (probable laptop sleep, unverified). Ollama models: `autosre-sre` (4B), `autosre-sre-1b` (1.7B); GGUFs in results/ (gitignored).
- Bring back: Docker Desktop up; `k3d cluster start autosre`; `$env:KUBECONFIG = (k3d kubeconfig write autosre)`; `kubectl -n shop get pods` (wait ~2 min); `Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList serve -WindowStyle Hidden`. Grafana: `kubectl -n monitoring port-forward svc/kps-grafana 3000:80`, then `python scripts/grafana_dashboard.py` (login admin/autosre).
- TOMORROW: 1) keep the laptop awake + plugged in (disable sleep); run `AUTOSRE_MODEL=autosre-sre-1b AUTOSRE_SETTLE=15 AUTOSRE_CLEAR=90 python harness/run.py --fixer agent --repeat 5` limited to chaos-pod-failure (check harness/run.py flags for an incident filter) to settle the outlier. 2) If it holds, a full 7x5 round with the 1.7B model for a new headline (~2 h). 3) Update README Results only after that.
- Caveats to keep honest: n=2 per incident so far; fine-tune data comes from the same 7 incidents (no generalisation claim); runs.jsonl has no round tags (identify rows by position: 180-186 = 4B v2, 187-200 = 1.7B).
- Other no-decision items: Temporal-wired harness.
- Kaggle: check no Interactive Session is running (GPU quota).

## 2026-12-24 14:10: round 9 DONE (see RESULTS.md / DECISIONS.md)
1.7B fine-tune, 35/35 fixed, mean 112 s vs 134 s base. Uncommitted: docs only (RESULTS, DECISIONS, NEXT). Pending your call: update README Results to make the 1.7B the headline, then commit/push. Cluster, Ollama still running; laptop AC sleep was disabled via powercfg (re-enable later: `powercfg /change standby-timeout-ac 30`). Nothing in flight.

## 2026-12-24 ~14:45: extras DONE (local commit, NOT pushed)
Grafana refreshed; `--fixer temporal` works (round 10, 7/7, 124 s). Everything stopped at the end: Temporal server + worker, n8n, Grafana port-forward, k3d cluster, Ollama; AC sleep restored to 30 min. To resume: see the "Bring back" steps in the 2026-12-23 HANDOFF; for the Temporal path also `docker start autosre-n8n`, `temporal server start-dev --headless --db-filename D:\AutoSRE\results\temporal.db`, and the worker with AUTOSRE_MODEL=autosre-sre-1b AUTOSRE_SETTLE=15 set.
Remaining (user): `git push` the local commit. Optional, bigger: generalisation test = add 2-3 NEW incident types to incidents/catalog.yaml, collect no training rows for them, and eval base vs fine-tune on them (needs no Kaggle if only evaluating the existing models).
