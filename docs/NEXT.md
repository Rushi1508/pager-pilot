# Handoff (written 2026-12-20 ~00:30)

## State (laptop shut down at ~00:40 on 2026-12-20; everything stopped cleanly)
- Cluster `autosre` was STOPPED (not deleted). Shop app was reset to a healthy state first.
- Eval round 2 (agent v3.1) was stopped at a run boundary: 23/35 agent runs, 100% fixed, mean MTTR 170 s (round 1: 89%, 163 s). Rows are in results/runs.jsonl (35 baseline + 23 agent). Round 1 archived in results/runs-round1.jsonl.
- Stopped: n8n container `autosre-n8n`, Temporal dev server + worker, `ollama serve`.

## Bring everything back (PowerShell, in this order)
1. Start Docker Desktop and wait until `docker info` works.
2. `k3d cluster start autosre`; then `$env:KUBECONFIG = (k3d kubeconfig write autosre)`; `kubectl -n shop get pods` (all Running; takes ~1-2 min).
3. `Start-Process "C:\Users\Manali Parikh\AppData\Local\Programs\Ollama\ollama.exe" -ArgumentList serve -WindowStyle Hidden`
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
