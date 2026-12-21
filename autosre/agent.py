"""LangGraph on-call agent: gather evidence (tools) -> diagnose (small LLM, JSON out) -> fix (allowlisted tool) -> verify -> loop (max 2)."""
import json, os, time
from typing import TypedDict, Callable, List
from langgraph.graph import StateGraph, END
from langchain_ollama import ChatOllama
from autosre import tools

MODEL = os.getenv("AUTOSRE_MODEL", "qwen3:4b")
SETTLE = int(os.getenv("AUTOSRE_SETTLE", "40"))   # first-attempt settle window (s); v3.1 default 40
KEEP_ALIVE = os.getenv("AUTOSRE_KEEP_ALIVE", "30m")  # keep model loaded between calls
ACTIONS = ["restart_deployment", "scale_deployment", "rollback_deployment", "set_memory_limit", "set_config", "none"]
SCHEMA = {"type": "object", "properties": {
    "root_cause": {"type": "string"},
    "action": {"type": "string", "enum": ACTIONS},
    "deployment": {"type": "string", "enum": ["web", "cart", "payments", ""]},
    "key": {"type": "string", "enum": ["ERROR_RATE", "LATENCY_MS", ""]},
    "value": {"type": "string"}},
    "required": ["root_cause", "action", "deployment", "key", "value"]}

SYSTEM = """You are an SRE on call for the 'shop' namespace (services web->cart->payments).
Pick ONE fix based on the evidence; the SYMPTOMS section is the most reliable. Rules:
- pod ImagePullBackOff/ErrImagePull/ErrImageNeverPull (IMAGE PULL FAILURE) after an update -> rollback_deployment on that deployment, never restart.
- OOMKilled / CrashLoopBackOff with low memory limit -> set_memory_limit (value in Mi, e.g. 96).
- deployment has 0 replicas -> scale_deployment (value "1").
- high error ratio and ConfigMap ERROR_RATE != 0 -> set_config key=ERROR_RATE value=0.
- high latency and ConfigMap LATENCY_MS > 100 -> set_config key=LATENCY_MS value=20.
- latency high but ConfigMap normal (network/CPU fault inside a pod) -> restart_deployment on the LIKELY SOURCE service.
- all healthy / a single pod already self-healed -> none.
- otherwise restart_deployment on the failing service. Use none only if all looks healthy.
Answer with JSON only."""

class S(TypedDict):
    evidence: str
    decision: dict
    log: List[str]
    attempts: int
    healthy: bool

def gather(s: S) -> S:
    # Alert-style settle: let any rollout finish, then give metric windows ~40s to reflect the post-rollout state.
    t0 = time.time()
    while time.time() - t0 < 60 and not tools.rollouts_settled(): time.sleep(3)
    time.sleep(SETTLE if s["attempts"] == 0 else 15)
    cm = tools.deployment_config("web").split("configmap=")[-1]
    ev = "\n".join(["# SYMPTOMS (rule-based, trust these)", tools.symptoms(), "# deployments", tools.deployment_summary(), "# pods", tools.pod_status(), "# recent warning events", tools.recent_events(8),
                    "# service metrics", tools.service_overview(), "# error logs", tools.error_logs(minutes=2), "# configmap", cm])
    ev = ev[:6000]   # previous attempts are appended after the cap so they are never cut
    if s["log"]: ev += "\n# previous attempts (did not fully fix it)\n" + "\n".join(s["log"])
    return {**s, "evidence": ev}

def diagnose(s: S) -> S:
    llm = ChatOllama(model=MODEL, temperature=0, format=SCHEMA, reasoning=False, num_ctx=4096, keep_alive=KEEP_ALIVE)
    out = llm.invoke([("system", SYSTEM), ("user", s["evidence"])])
    try: d = json.loads(out.content)
    except Exception: d = {"root_cause": "unparseable", "action": "none", "deployment": "", "key": "", "value": ""}
    return {**s, "decision": d}

def fix(s: S) -> S:
    d = s["decision"]; a = d.get("action"); dep = d.get("deployment", ""); res = "skipped"
    try:
        if a == "restart_deployment": res = tools.restart_deployment(dep)
        elif a == "scale_deployment": n = int(d.get("value") or 0); res = tools.scale_deployment(dep, n if 1 <= n <= 3 else 1)
        elif a == "rollback_deployment": res = tools.rollback_deployment(dep)
        elif a == "set_memory_limit": mi = int(d.get("value") or 0); res = tools.set_memory_limit(dep, mi if 32 <= mi <= 256 else 96)
        elif a == "set_config":
            res = tools.set_config(d["key"], d["value"])
            for x in sorted(tools.ALLOWED_DEPLOYS): tools.restart_deployment(x)
    except Exception as e: res = f"ERROR {e}"
    return {**s, "attempts": s["attempts"] + 1, "log": s["log"] + [f"attempt {s['attempts']+1}: {json.dumps(d)} -> {res}"]}

def build(is_healthy: Callable[[], bool], settle_s: int = 90):
    def verify(s: S) -> S:
        t0 = time.time(); ok = False
        while time.time() - t0 < settle_s:
            if is_healthy(): ok = True; break
            time.sleep(5)
        return {**s, "healthy": ok}
    g = StateGraph(S)
    for n, f in [("gather", gather), ("diagnose", diagnose), ("fix", fix), ("verify", verify)]: g.add_node(n, f)
    g.set_entry_point("gather"); g.add_edge("gather", "diagnose"); g.add_edge("diagnose", "fix"); g.add_edge("fix", "verify")
    g.add_conditional_edges("verify", lambda s: END if s["healthy"] or s["attempts"] >= 2 else "gather")
    return g.compile()

def respond(is_healthy: Callable[[], bool]) -> dict:
    final = build(is_healthy).invoke({"evidence": "", "decision": {}, "log": [], "attempts": 0, "healthy": False})
    return {"attempts": final["attempts"], "log": final["log"]}
