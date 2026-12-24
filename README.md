# PagerPilot

LangGraph on-call agent for Kubernetes: diagnoses, fixes and verifies injected failures on a local k3d cluster.
The Python package and local cluster are named `autosre`, the project's original name.
$0 budget, 16 GB RAM, CPU-only: tools (PromQL, kubectl, Loki) do the heavy lifting; a 4B model (`qwen3:4b` via Ollama) reasons over short pre-digested summaries.

## Results
Demo shop app on a local k3d cluster (not production), 7 incident types x 5 runs each, agent v3.2 + `qwen3:4b` on CPU ([full tables](docs/RESULTS.md), round 7):
- 35 of 35 runs back to healthy; mean MTTR 134 s, median 122 s.
- Scripted reference fix (already knows the answer): 36 s mean.
- First eval round for comparison: 31 of 35 fixed, 163 s mean.
- In the `chaos-pod-kill` incident the correct action is to do nothing, because the pod self-heals.
- Caveat: on `chaos-pod-failure` the image-pull flag misfired (right result, wrong reason); see docs/RESULTS.md.

## Layout
- `app/`, `k8s/`  demo shop (web -> cart -> payments + loadgen), Prometheus/Grafana/Loki Helm values
- `incidents/catalog.yaml`  7 incidents (5 kubectl-injected, 2 Chaos Mesh PodChaos); `chaos/` experiment manifests
- `autosre/tools.py`  read + allowlisted fix tools; `autosre/mcp_server.py` exposes them over MCP
- `autosre/agent.py`  LangGraph: gather -> diagnose (LLM, JSON schema) -> fix -> verify (max 2 attempts)
- `harness/run.py`  inject -> detect -> fix -> verify, logs MTTR to `results/runs.jsonl`; `harness/report.py` summarises
- `docs/`  DECISIONS.md, PROGRESS.md

## Quick start (Windows, Docker Desktop)
1. `k3d cluster create autosre --image rancher/k3s:v1.31.5-k3s1 --servers 1 --agents 1 --no-lb --k3s-arg "--disable=traefik@server:0" --kubeconfig-update-default=false`
2. `$env:KUBECONFIG = (k3d kubeconfig write autosre)`; `docker build -t autosre-shop:0.1 app`; `k3d image import autosre-shop:0.1 -c autosre`
3. `kubectl apply -f k8s/app.yaml`; helm install `kube-prometheus-stack` (`k8s/prom-values.yaml`), `loki-stack` (`k8s/loki-values.yaml`), `chaos-mesh`
4. `ollama serve`; `ollama pull qwen3:4b`
5. `python harness/run.py --fixer baseline|agent --repeat 5`, then `python harness/report.py`
