# AutoSRE

Multi-agent on-call system for Kubernetes: detects, diagnoses and fixes injected failures on a local k3d cluster.
$0 budget, 16 GB RAM, CPU-only: tools (PromQL, kubectl, Loki) do the heavy lifting; a 4B model (`qwen3:4b` via Ollama) reasons over short pre-digested summaries.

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
