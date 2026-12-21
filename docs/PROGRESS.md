# Progress
- [x] Phase 0: k3d (k3s v1.31.5), demo app, Prometheus+Grafana (admin/autosre), Loki+Promtail
- [x] Phase 1: harness, 7 incidents (5 kubectl, 2 Chaos Mesh PodChaos), oracle baseline 35/35, MTTR 36 s
- [x] Phase 2: tools.py (7 read, 5 allowlisted fix) + MCP server (14 tools, lists OK; agent calls tools.py directly)
- [x] Phase 3: LangGraph agent v3, 31/35 = 89%, mean MTTR 163 s (see RESULTS.md)
- [~] Phase 4: round 1 eval done (70 runs). Next: v3.1 re-eval; optional Kaggle LoRA fine-tune on diagnosis traces (results/runs.jsonl logs)
- [x] Phase 5 (b): Temporal workflow (autosre/workflow.py, activities.py) + n8n webhook notify verified; Argo CD skipped by decision
- [~] Eval round 2 (agent v3.1): 23/35 at 100%, stopped cleanly; 12 runs left. See docs/NEXT.md
