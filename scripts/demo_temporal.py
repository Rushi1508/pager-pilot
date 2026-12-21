"""Demo: inject an incident, hand it to the Temporal workflow, print the result (n8n gets notified)."""
import asyncio, pathlib, sys, time, uuid, yaml
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "harness"))
import run as H
from temporalio.client import Client
from autosre.workflow import IncidentResponse
from autosre.activities import QUEUE

async def main(inc_id):
    inc = next(i for i in yaml.safe_load((ROOT / "incidents/catalog.yaml").read_text())["incidents"] if i["id"] == inc_id)
    H.reset(); t0 = time.time(); H.sh(inc["inject"]["cmd"].replace("chaos/", (ROOT / "chaos").as_posix() + "/"))
    c = await Client.connect("localhost:7233")
    print(await c.execute_workflow(IncidentResponse.run, args=[inc_id, t0], id=f"inc-{inc_id}-{uuid.uuid4().hex[:6]}", task_queue=QUEUE))

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "scaled-to-zero"))
