"""Temporal: durable incident response. Workflow = respond (agent, retried) -> notify (n8n webhook).
Run the worker: python -m autosre.workflow    (needs `temporal server start-dev` on localhost:7233)"""
import asyncio
from datetime import timedelta
from temporalio import workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy
from temporalio.worker import Worker

with workflow.unsafe.imports_passed_through():
    from autosre.activities import respond, notify, QUEUE

@workflow.defn
class IncidentResponse:
    @workflow.run
    async def run(self, incident: str, started_at: float) -> dict:
        res = await workflow.execute_activity(respond, incident, start_to_close_timeout=timedelta(minutes=20),
                                              retry_policy=RetryPolicy(maximum_attempts=2))
        res["mttr_s"] = round(workflow.now().timestamp() - started_at)
        await workflow.execute_activity(notify, res, start_to_close_timeout=timedelta(seconds=30),
                                        retry_policy=RetryPolicy(maximum_attempts=5, initial_interval=timedelta(seconds=2)))
        return res

async def main():
    c = await Client.connect("localhost:7233")
    async with Worker(c, task_queue=QUEUE, workflows=[IncidentResponse], activities=[respond, notify]):
        print("worker up", flush=True); await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
