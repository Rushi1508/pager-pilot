"""Plain-Python tool layer. Every function returns a SHORT string (LLM-friendly). Read tools + allowlisted fix tools, namespace-scoped."""
import calendar, json, shlex, subprocess, time, urllib.parse

NS = "shop"
ALLOWED_DEPLOYS = {"web", "cart", "payments"}
CM = "shop-config"
CM_KEYS = {"ERROR_RATE", "LATENCY_MS"}
PROM = "/api/v1/namespaces/monitoring/services/kps-kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query="
LOKI = "/api/v1/namespaces/monitoring/services/loki:3100/proxy/loki/api/v1/query_range?"

def _k(*args) -> str:
    for _ in range(4):
        r = subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=60)
        if r.returncode and "already been triggered" in r.stderr: time.sleep(2); continue
        break
    if r.returncode: return f"ERROR: {r.stderr.strip()[:300]}"
    return r.stdout

def _dep(name):
    if name not in ALLOWED_DEPLOYS: raise ValueError(f"deployment must be one of {sorted(ALLOWED_DEPLOYS)}")
    return name

# ---------- read tools ----------
def prom_query(promql: str) -> str:
    """Run a PromQL instant query; returns up to 10 series as 'labels = value'."""
    out = _k("get", "--raw", PROM + urllib.parse.quote(promql))
    if out.startswith("ERROR"): return out
    res = json.loads(out)["data"]["result"][:10]
    if not res: return "no data"
    return "\n".join(f"{ {k: v for k, v in r['metric'].items() if k in ('service','code','pod','deployment','le')} } = {float(r['value'][1]):.4g}" for r in res)

def service_overview() -> str:
    """Per-service request rate, error ratio and p95 latency (last 1m)."""
    q = {"rps": 'sum by(service)(rate(app_requests_total[1m]))',
         "err": 'sum by(service)(rate(app_requests_total{code="500"}[1m]))/sum by(service)(rate(app_requests_total[1m]))',
         "p95_s": 'histogram_quantile(0.95,sum by(service,le)(rate(app_request_seconds_bucket[1m])))'}
    return "\n".join(f"{n}:\n{prom_query(v)}" for n, v in q.items())

def _series(q):
    out = _k("get", "--raw", PROM + urllib.parse.quote(q))
    if out.startswith("ERROR"): return {}
    return {r["metric"].get("service", ""): float(r["value"][1]) for r in json.loads(out)["data"]["result"] if r["value"][1] != "NaN"}

def symptoms() -> str:
    """Rule-based digest of what is abnormal right now (units explicit). Empty-ish when healthy."""
    flags = []
    err = _series('sum by(service)(rate(app_requests_total{code="500"}[1m]))/sum by(service)(rate(app_requests_total[1m]))')
    p95 = _series('histogram_quantile(0.95,sum by(service,le)(rate(app_request_seconds_bucket[1m])))')
    for s in ("web", "cart", "payments"):
        if err.get(s, 0) > 0.05: flags.append(f"HIGH ERROR RATE on {s}: {err[s]*100:.0f}% of requests fail (normal <5%)")
        if p95.get(s, 0) > 0.3: flags.append(f"HIGH LATENCY on {s}: p95={p95[s]*1000:.0f} ms (normal ~100 ms)")
    slow = [s for s in ("web", "cart", "payments") if p95.get(s, 0) > 0.3]
    cm0 = json.loads(_k("-n", NS, "get", "cm", CM, "-o", "json")).get("data", {})
    if slow and float(cm0.get("LATENCY_MS", 20)) <= 100:
        flags.append(f"LIKELY SOURCE of latency: {slow[-1]} (deepest slow service in chain web->cart->payments; config is normal, so a fault inside this pod, e.g. network or CPU) -> restart_deployment {slow[-1]}")
    for x in json.loads(_k("-n", NS, "get", "deploy", "-o", "json"))["items"]:
        n, st = x["metadata"]["name"], x["status"]
        if n == "loadgen": continue
        if x["spec"]["replicas"] == 0: flags.append(f"{n} is SCALED TO 0 replicas")
        elif (st.get("readyReplicas") or 0) < x["spec"]["replicas"]: flags.append(f"{n} NOT READY ({st.get('readyReplicas') or 0}/{x['spec']['replicas']} ready)")
    for pd in json.loads(_k("-n", NS, "get", "pods", "-o", "json"))["items"]:
        cs = (pd["status"].get("containerStatuses") or [{}])[0]
        if (cs.get("lastState", {}).get("terminated") or {}).get("reason") == "OOMKilled" or (cs.get("state", {}).get("terminated") or {}).get("reason") == "OOMKilled":
            app = pd["metadata"]["labels"].get("app", "?")
            flags.append(f"{app} was OOMKilled (container memory limit too low) -> set_memory_limit {app} 96")
    dep_img = {x["metadata"]["name"]: x["spec"]["template"]["spec"]["containers"][0]["image"]
               for x in json.loads(_k("-n", NS, "get", "deploy", "-o", "json"))["items"]}
    for pd in json.loads(_k("-n", NS, "get", "pods", "-o", "json"))["items"]:
        cs = (pd["status"].get("containerStatuses") or [{}])[0]
        w = (cs.get("state", {}).get("waiting") or {}).get("reason", "")
        if w in ("ImagePullBackOff", "ErrImagePull", "ErrImageNeverPull", "InvalidImageName"):
            app = pd["metadata"]["labels"].get("app", "?")
            # v3.3: a pod whose image differs from its deployment spec was altered by chaos, not a bad rollout
            if pd["spec"]["containers"][0]["image"] != dep_img.get(app): continue
            flags.append(f"{app} IMAGE PULL FAILURE ({w}): bad image after an update; restart will NOT help -> rollback_deployment {app}")
    cm = json.loads(_k("-n", NS, "get", "cm", CM, "-o", "json")).get("data", {})
    if float(cm.get("ERROR_RATE", 0)) > 0: flags.append(f"CONFIG: ERROR_RATE={cm['ERROR_RATE']} (normal 0) -> injects failures")
    if float(cm.get("LATENCY_MS", 20)) > 100: flags.append(f"CONFIG: LATENCY_MS={cm['LATENCY_MS']} (normal 20) -> slows every service")
    return "\n".join(flags) or "no abnormal symptoms detected"

def pod_status() -> str:
    """One line per pod in the shop namespace: phase, ready, restarts, last termination reason."""
    d = json.loads(_k("-n", NS, "get", "pods", "-o", "json"))
    lines = []
    for p in d["items"]:
        cs = (p["status"].get("containerStatuses") or [{}])[0]
        waiting = (cs.get("state", {}).get("waiting") or {}).get("reason", "")
        last = (cs.get("lastState", {}).get("terminated") or {}).get("reason", "")
        lines.append(f"{p['metadata']['name']} phase={p['status']['phase']} ready={cs.get('ready')} restarts={cs.get('restartCount')} waiting={waiting} last_term={last}")
    return "\n".join(lines) or "no pods"

def deployment_summary() -> str:
    """One line per deployment: desired / ready / updated replicas and image."""
    d = json.loads(_k("-n", NS, "get", "deploy", "-o", "json"))
    return "\n".join(f"{x['metadata']['name']}: desired={x['spec']['replicas']} ready={x['status'].get('readyReplicas') or 0} "
                     f"updated={x['status'].get('updatedReplicas') or 0} image={x['spec']['template']['spec']['containers'][0]['image']}"
                     for x in d["items"] if x["metadata"]["name"] != "loadgen")

def rollouts_settled() -> bool:
    """True when every deployment has finished rolling out (updated == ready == desired, no old pods)."""
    d = json.loads(_k("-n", NS, "get", "deploy", "-o", "json"))
    return all(x["spec"]["replicas"] == 0 or (x["status"].get("updatedReplicas") or 0) == (x["status"].get("readyReplicas") or 0) == x["status"].get("replicas") == x["spec"]["replicas"] for x in d["items"])

def recent_events(limit: int = 12, since_s: int = 120) -> str:
    """Warning events from the last `since_s` seconds, only for pods/deployments that still exist."""
    live = {p["metadata"]["name"] for p in json.loads(_k("-n", NS, "get", "pods", "-o", "json"))["items"]}
    d = json.loads(_k("-n", NS, "get", "events", "--field-selector", "type=Warning", "-o", "json"))
    now = time.time(); out = []
    for e in d["items"]:
        ts = e.get("lastTimestamp") or e["metadata"]["creationTimestamp"]
        if calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")) < now - since_s: continue
        if e["involvedObject"]["name"] in live or e["involvedObject"]["kind"] == "Deployment": out.append((ts, e))
    return "\n".join(f"{e['involvedObject']['name']}: {e['reason']}: {e['message'][:140]}" for _, e in sorted(out, key=lambda x: x[0])[-limit:]) or "no recent warning events"

def deployment_config(name: str) -> str:
    """Image, replicas, resource limits and env of one deployment, plus the shared ConfigMap values."""
    d = json.loads(_k("-n", NS, "get", "deploy", _dep(name), "-o", "json"))
    c = d["spec"]["template"]["spec"]["containers"][0]
    cm = json.loads(_k("-n", NS, "get", "cm", CM, "-o", "json")).get("data", {})
    return f"image={c['image']} replicas={d['spec']['replicas']} limits={c.get('resources',{}).get('limits')} configmap={cm}"

def rollout_history(name: str) -> str:
    """Revision history of a deployment (for choosing a rollback)."""
    return _k("-n", NS, "rollout", "history", f"deploy/{_dep(name)}").strip()

def error_logs(service: str = "", minutes: int = 5, limit: int = 8) -> str:
    """Recent ERROR log lines from Loki (optionally one service); duplicates collapsed with counts."""
    sel = '{namespace="shop"} |= "\\"level\\": \\"error\\""' if not service else f'{{namespace="shop",app="{_dep(service)}"}} |= "\\"level\\": \\"error\\""'
    now = int(time.time())
    qs = urllib.parse.urlencode({"query": sel, "start": (now - minutes * 60) * 10**9, "end": now * 10**9, "limit": 500})
    out = _k("get", "--raw", LOKI + qs)
    if out.startswith("ERROR"): return out
    counts = {}
    for s in json.loads(out)["data"]["result"]:
        for _, line in s["values"]:
            try: j = json.loads(line); key = f"{j.get('service')}: {j.get('msg')}"
            except Exception: key = line[:120]
            counts[key] = counts.get(key, 0) + 1
    return "\n".join(f"{n}x {k}" for k, n in sorted(counts.items(), key=lambda x: -x[1])[:limit]) or "no error logs"

# ---------- fix tools (allowlisted) ----------
def restart_deployment(name: str) -> str:
    return _k("-n", NS, "rollout", "restart", f"deploy/{_dep(name)}").strip()

def scale_deployment(name: str, replicas: int) -> str:
    if not 1 <= replicas <= 3: return "ERROR: replicas must be 1..3"
    return _k("-n", NS, "scale", f"deploy/{_dep(name)}", f"--replicas={replicas}").strip()

def rollback_deployment(name: str) -> str:
    """Roll back to the newest earlier revision whose image differs from the current one (skips no-op restart revisions)."""
    _dep(name)
    dep = json.loads(_k("-n", NS, "get", "deploy", name, "-o", "json"))
    cur = dep["spec"]["template"]["spec"]["containers"][0]["image"]
    rss = json.loads(_k("-n", NS, "get", "rs", "-l", f"app={name}", "-o", "json"))["items"]
    revs = sorted(((int(r["metadata"]["annotations"].get("deployment.kubernetes.io/revision", 0)),
                    r["spec"]["template"]["spec"]["containers"][0]["image"]) for r in rss), reverse=True)
    for rev, img in revs:
        if img != cur: return _k("-n", NS, "rollout", "undo", f"deploy/{name}", f"--to-revision={rev}").strip()
    return _k("-n", NS, "rollout", "undo", f"deploy/{name}").strip()

def set_memory_limit(name: str, mi: int) -> str:
    if not 32 <= mi <= 256: return "ERROR: memory limit must be 32..256 Mi"
    return _k("-n", NS, "set", "resources", f"deploy/{_dep(name)}", f"--limits=memory={mi}Mi").strip()

def set_config(key: str, value: str) -> str:
    """Patch shop-config (ERROR_RATE or LATENCY_MS); caller should then restart deployments."""
    if key not in CM_KEYS: return f"ERROR: key must be one of {sorted(CM_KEYS)}"
    return _k("-n", NS, "patch", "cm", CM, "--type", "merge", "-p", json.dumps({"data": {key: str(value)}})).strip()

READ_TOOLS = [symptoms, deployment_summary, service_overview, prom_query, pod_status, recent_events, deployment_config, rollout_history, error_logs]
FIX_TOOLS = [restart_deployment, scale_deployment, rollback_deployment, set_memory_limit, set_config]
