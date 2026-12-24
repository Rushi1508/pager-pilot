# PagerPilot

LangGraph on-call agent for Kubernetes: diagnoses, fixes and verifies injected failures on a local k3d cluster.
The Python package and local cluster are named `autosre`, the project's original name.
$0 budget, 16 GB RAM, CPU-only: tools (PromQL, kubectl, Loki) do the heavy lifting; a small model (a fine-tuned Qwen3-1.7B, or base `qwen3:4b`, via Ollama) reasons over short pre-digested summaries.

## Results
Demo shop app on a local k3d cluster (not production), 7 incident types x 5 runs each, CPU only ([full tables](docs/RESULTS.md)):
- Headline (round 9): agent v3.3 + a LoRA fine-tuned Qwen3-1.7B (`autosre-sre-1b`): 35 of 35 runs back to healthy, all on the first attempt; mean MTTR 112 s, median 118 s.
- Base model for comparison (round 7, agent v3.2 + `qwen3:4b`): 35 of 35, mean MTTR 134 s, median 122 s. The fine-tune is about 16% faster.
- Scripted reference fix (already knows the answer): 36 s mean.
- First eval round: 31 of 35 fixed, 163 s mean.
- In the `chaos-pod-kill` incident the correct action is to do nothing, because the pod self-heals.
- Caveats: the fine-tune data comes from these same 7 incidents, so this is not evidence of generalisation. Round 7 ran agent v3.2 and round 9 ran v3.3, so part of the gap on `chaos-pod-failure` is the code fix, not the model.

## Layout
- `app/`, `k8s/`  demo shop (web -> cart -> payments + loadgen), Prometheus/Grafana/Loki Helm values
- `incidents/catalog.yaml`  7 incidents (5 kubectl-injected, 2 Chaos Mesh PodChaos); `chaos/` experiment manifests
- `autosre/tools.py`  read + allowlisted fix tools; `autosre/mcp_server.py` exposes them over MCP
- `autosre/agent.py`  LangGraph: gather -> diagnose (LLM, JSON schema) -> fix -> verify (max 2 attempts)
- `harness/run.py`  inject -> detect -> fix -> verify (`--fixer baseline|agent|temporal`; `temporal` runs the agent as a Temporal workflow with an n8n notify), logs MTTR to `results/runs.jsonl`; `harness/report.py` summarises
- `docs/`  DECISIONS.md, PROGRESS.md

## Quick start (Windows, Docker Desktop)
1. `k3d cluster create autosre --image rancher/k3s:v1.31.5-k3s1 --servers 1 --agents 1 --no-lb --k3s-arg "--disable=traefik@server:0" --kubeconfig-update-default=false`
2. `$env:KUBECONFIG = (k3d kubeconfig write autosre)`; `docker build -t autosre-shop:0.1 app`; `k3d image import autosre-shop:0.1 -c autosre`
3. `kubectl apply -f k8s/app.yaml`; helm install `kube-prometheus-stack` (`k8s/prom-values.yaml`), `loki-stack` (`k8s/loki-values.yaml`), `chaos-mesh`
4. `ollama serve`; `ollama pull qwen3:4b`
5. `python harness/run.py --fixer baseline|agent --repeat 5`, then `python harness/report.py`
