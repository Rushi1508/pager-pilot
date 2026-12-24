"""Chaos harness: inject an incident, wait for health to break, run a fixer, wait for recovery, log MTTR.
Usage: python harness/run.py --fixer baseline|agent|temporal|none [--incident ID] [--repeat N]
Needs KUBECONFIG set (k3d kubeconfig write autosre)."""
import argparse, json, shlex, subprocess, time, urllib.parse, pathlib, yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROM = "/api/v1/namespaces/monitoring/services/kps-kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query="
ERR_Q = 'sum(rate(app_requests_total{service="web",code="500"}[1m]))/clamp_min(sum(rate(app_requests_total{service="web"}[1m])),0.001)'
P95_Q = 'histogram_quantile(0.95,sum by(le)(rate(app_request_seconds_bucket{service="web"}[1m])))'

def sh(cmd: str, check=True) -> str:
    out = ""
    for part in cmd.split(" && "):
        for attempt in range(4):
            r = subprocess.run(shlex.split(part), capture_output=True, text=True)
            if r.returncode and "already been triggered" in r.stderr: time.sleep(2); continue
            break
        if check and r.returncode: raise RuntimeError(f"{part}\n{r.stderr}")
        out += r.stdout
    return out

def prom(q: str):
    d = json.loads(sh(f"kubectl get --raw {PROM}{urllib.parse.quote(q)}"))
    res = d["data"]["result"]
    return float(res[0]["value"][1]) if res else None

def pods_ok() -> bool:
    d = json.loads(sh("kubectl -n shop get deploy -o json"))
    def ok(x):
        s, want = x["status"], x["spec"]["replicas"]
        return (want >= 1 and (s.get("readyReplicas") or 0) >= want and (s.get("updatedReplicas") or 0) == want
                and not s.get("unavailableReplicas") and s.get("observedGeneration") == x["metadata"]["generation"]
                and s.get("replicas") == want)   # replicas==want => old ReplicaSet pods fully gone
    return all(ok(x) for x in d["items"])

def health():
    err, p95 = prom(ERR_Q), prom(P95_Q)
    ok = pods_ok() and (err or 0) < 0.05 and (p95 is None or p95 != p95 or p95 < 0.3)
    return ok, {"err": err, "p95": p95}

def stable(pred, secs=20):
    """True only if pred holds for `secs` straight seconds."""
    def f():
        t0 = time.time()
        while time.time() - t0 < secs:
            if not pred(): return False
            time.sleep(4)
        return True
    return f

def wait_for(pred, timeout, every=5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred(): return time.time()
        time.sleep(every)
    return None

def reset():
    """Return the shop to its pristine manifest state before every injection."""
    sh(f"kubectl delete -f {(ROOT / 'chaos').as_posix()} --ignore-not-found", check=False)
    sh(f"kubectl apply -f {(ROOT / 'k8s/app.yaml').as_posix()}")
    for d in ("web", "cart", "payments"): sh(f"kubectl -n shop rollout status deploy/{d} --timeout=180s")

def run_one(inc, fixer, timeout=300):
    reset()
    assert wait_for(lambda: health()[0], 240), "cluster not healthy before injection"
    import os; time.sleep(int(os.getenv('AUTOSRE_CLEAR', '0')))   # let previous incident's log/metric windows drain
    t_inj = time.time(); sh(inc["inject"]["cmd"].replace("chaos/", (ROOT / "chaos").as_posix() + "/"))
    t_det = wait_for(lambda: not health()[0], 120, every=3)
    rec = {"incident": inc["id"], "fixer": fixer, "t_inject": t_inj, "detected_s": (t_det - t_inj) if t_det else None}
    if t_det and fixer == "agent":
        import sys; sys.path.insert(0, str(ROOT)); from autosre import agent
        t_fix = time.time(); r = agent.respond(lambda: health()[0]); rec["fix_applied_s"] = t_fix - t_inj; rec["agent"] = r
    if t_det and fixer == "temporal":   # durable path: Temporal workflow -> agent activity -> n8n notify (worker + server must be up)
        import sys, asyncio, uuid; sys.path.insert(0, str(ROOT))
        from temporalio.client import Client
        from autosre.workflow import IncidentResponse
        from autosre.activities import QUEUE
        async def go():
            c = await Client.connect("localhost:7233")
            return await c.execute_workflow(IncidentResponse.run, args=[inc["id"], t_inj], id=f"run-{inc['id']}-{uuid.uuid4().hex[:6]}", task_queue=QUEUE)
        t_fix = time.time(); rec["agent"] = asyncio.run(go()); rec["fix_applied_s"] = t_fix - t_inj
    if t_det and fixer == "baseline":
        t_fix = time.time(); sh(inc["fix_ref"]); rec["fix_applied_s"] = t_fix - t_inj
    t_ok = wait_for(stable(lambda: health()[0]), timeout, every=1) if t_det else t_inj
    rec["recovered"] = bool(t_ok and (t_det is not None)); rec["mttr_s"] = (t_ok - t_inj) if (t_ok and t_det) else None
    if not rec["recovered"]: sh(inc["fix_ref"], check=False)   # always restore for next run
    return rec

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--fixer", default="baseline"); ap.add_argument("--incident")
    ap.add_argument("--repeat", type=int, default=1); a = ap.parse_args()
    cat = yaml.safe_load((ROOT / "incidents/catalog.yaml").read_text())["incidents"]
    out = ROOT / "results"; out.mkdir(exist_ok=True)
    for _ in range(a.repeat):
        for inc in cat:
            if a.incident and inc["id"] != a.incident: continue
            try: rec = run_one(inc, a.fixer)
            except Exception as e:
                rec = {"incident": inc["id"], "fixer": a.fixer, "error": str(e)[:300], "recovered": False, "mttr_s": None}
                try: sh(inc["fix_ref"], check=False)
                except Exception: pass
            print(json.dumps(rec))
            with open(out / "runs.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")

