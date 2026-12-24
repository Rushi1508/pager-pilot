"""Build + push the AutoSRE MTTR dashboard to Grafana (via port-forward on :3000).
Data: results/runs.jsonl embedded as TestData CSV (no extra plugins). Re-run to refresh.
Usage: kubectl -n monitoring port-forward svc/kps-grafana 3000:80 ; python scripts/grafana_dashboard.py
"""
import json, base64, urllib.request, statistics as st
from collections import defaultdict

G = "http://localhost:3000"
AUTH = "Basic " + base64.b64encode(b"admin:autosre").decode()

def call(method, path, body=None):
    req = urllib.request.Request(G + path, method=method, headers={"Authorization": AUTH, "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()[:300]}

rows = [json.loads(l) for l in open("results/runs.jsonl", encoding="utf-8-sig") if l.strip()]
by = defaultdict(lambda: defaultdict(list))
for r in rows:
    if r.get("mttr_s") is not None and r.get("recovered"):
        by[r["incident"]][r["fixer"]].append(r["mttr_s"])
inc = sorted(by)
f = lambda v: round(st.mean(v), 1) if v else 0
per_inc = "incident,baseline_s,agent_s\n" + "\n".join(f"{i},{f(by[i]['baseline'])},{f(by[i]['agent'])}" for i in inc)
agent = [r for r in rows if r["fixer"] == "agent"]
series = "run,mttr_s\n" + "\n".join(f"{n},{round(r['mttr_s'],1)}" for n, r in enumerate(agent, 1) if r.get("mttr_s") is not None)
fixrate = 100 * sum(bool(r["recovered"]) for r in agent) / len(agent)
allm = [r["mttr_s"] for r in agent if r.get("mttr_s") is not None and r["recovered"]]
basem = [r["mttr_s"] for r in rows if r["fixer"] == "baseline" and r.get("mttr_s") is not None]

ds = call("GET", "/api/datasources/name/AutoSRE-TestData")
if "id" not in ds:
    ds = call("POST", "/api/datasources", {"name": "AutoSRE-TestData", "type": "grafana-testdata-datasource", "access": "proxy"})
    if "error" in ds or "datasource" not in ds:
        ds = call("POST", "/api/datasources", {"name": "AutoSRE-TestData", "type": "testdata", "access": "proxy"})
    ds = ds.get("datasource", ds)
D = {"type": ds.get("type", "testdata"), "uid": ds["uid"]}

def tgt(csv): return [{"refId": "A", "datasource": D, "scenarioId": "csv_content", "csvContent": csv}]
def stat(i, x, title, val, unit, y=0):
    return {"id": i, "type": "stat", "title": title, "gridPos": {"x": x, "y": y, "w": 6, "h": 4},
            "datasource": D, "targets": tgt(f"v\n{val}"), "fieldConfig": {"defaults": {"unit": unit, "decimals": 1}, "overrides": []}}
dash = {"uid": "autosre-mttr", "title": "AutoSRE MTTR", "schemaVersion": 39, "time": {"from": "now-6h", "to": "now"},
 "panels": [
  stat(1, 0, "Agent mean MTTR (all recovered runs)", f(allm), "s"),
  stat(2, 6, "Oracle baseline mean MTTR", f(basem), "s"),
  stat(3, 12, "Agent fix rate (all logged runs)", round(fixrate, 1), "percent"),
  stat(4, 18, "Agent runs logged", len(agent), "none"),
  {"id": 5, "type": "barchart", "title": "Mean MTTR by incident: baseline vs agent", "gridPos": {"x": 0, "y": 4, "w": 24, "h": 9},
   "datasource": D, "targets": tgt(per_inc), "options": {"xField": "incident", "legend": {"displayMode": "list"}},
   "fieldConfig": {"defaults": {"unit": "s"}, "overrides": []}},
  {"id": 6, "type": "timeseries", "title": "Agent MTTR per run (chronological, includes all rounds)", "gridPos": {"x": 0, "y": 13, "w": 24, "h": 9},
   "datasource": D, "targets": tgt(series), "fieldConfig": {"defaults": {"unit": "s", "custom": {"drawStyle": "points", "pointSize": 6}}, "overrides": []}},
 ]}
print(call("POST", "/api/dashboards/db", {"dashboard": dash, "overwrite": True}))
