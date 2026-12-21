"""Temporal activities (run outside the workflow sandbox)."""
import asyncio, json, sys, urllib.request, pathlib
from temporalio import activity

ROOT = pathlib.Path(__file__).resolve().parent.parent
N8N = "http://localhost:5678/webhook/autosre-incident"
QUEUE = "autosre"

@activity.defn
async def respond(incident: str) -> dict:
    sys.path.insert(0, str(ROOT / "harness")); sys.path.insert(0, str(ROOT))
    import run as H
    from autosre import agent
    def work():
        return agent.respond(lambda: H.health()[0])
    r = await asyncio.get_running_loop().run_in_executor(None, work)
    healthy = await asyncio.get_running_loop().run_in_executor(None, lambda: H.wait_for(H.stable(lambda: H.health()[0]), 120, every=1))
    acts = [json.loads(l.split(": ", 1)[1].split(" -> ")[0]).get("action") for l in r["log"]]
    return {"incident": incident, "status": "resolved" if healthy else "unresolved", "attempts": r["attempts"], "action": ",".join(acts)}

@activity.defn
async def notify(payload: dict) -> str:
    req = urllib.request.Request(N8N, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=10).read().decode()

