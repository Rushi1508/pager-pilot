"""Phase 4 data collection: inject each incident, capture the agent's evidence text (no LLM call), pair it with the
oracle decision, write chat-format JSONL for LoRA fine-tuning. Run ONLY when no eval is running (shares the cluster).
Usage: python scripts/collect_dataset.py [--repeat 6]  -> results/finetune.jsonl"""
import argparse, json, sys, time, pathlib, yaml
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "harness"))
import run as H
from autosre import tools, agent

ORACLE = {  # incident id -> oracle decision (matches the SYSTEM rules in agent.py)
    "bad-config-errors": dict(action="set_config", deployment="web", key="ERROR_RATE", value="0"),
    "slow-latency": dict(action="set_config", deployment="web", key="LATENCY_MS", value="20"),
    "bad-image": dict(action="rollback_deployment", deployment="payments", key="", value=""),
    "oom-low-limit": dict(action="set_memory_limit", deployment="cart", key="", value="96"),
    "scaled-to-zero": dict(action="scale_deployment", deployment="cart", key="", value="1"),
    "chaos-pod-failure": dict(action="restart_deployment", deployment="cart", key="", value=""),
    "chaos-pod-kill": dict(action="restart_deployment", deployment="payments", key="", value=""),
}

def evidence():
    cm = tools.deployment_config("web").split("configmap=")[-1]
    ev = "\n".join(["# SYMPTOMS (rule-based, trust these)", tools.symptoms(), "# deployments", tools.deployment_summary(), "# pods", tools.pod_status(), "# recent warning events", tools.recent_events(8),
                    "# service metrics", tools.service_overview(), "# error logs", tools.error_logs(minutes=2), "# configmap", cm])
    return ev[:6000]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--repeat", type=int, default=6); a = ap.parse_args()
    cat = yaml.safe_load((ROOT / "incidents/catalog.yaml").read_text())["incidents"]
    with open(ROOT / "results/finetune.jsonl", "a") as f:
        for _ in range(a.repeat):
            for inc in cat:
                H.reset(); H.wait_for(lambda: H.health()[0], 240)
                H.sh(inc["inject"]["cmd"].replace("chaos/", (ROOT / "chaos").as_posix() + "/"))
                H.wait_for(lambda: not H.health()[0], 120, every=3); time.sleep(40)
                o = ORACLE.get(inc["id"]);
                if not o: continue  # TODO fill oracle for new incidents
                d = {"root_cause": inc.get("description", inc["id"]), **o}
                f.write(json.dumps({"messages": [{"role": "system", "content": agent.SYSTEM}, {"role": "user", "content": evidence()},
                                                 {"role": "assistant", "content": json.dumps(d)}]}) + "\n"); f.flush()
                H.sh(inc["fix_ref"], check=False)
