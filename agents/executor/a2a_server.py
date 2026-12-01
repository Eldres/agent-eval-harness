import json

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.fastapi_routes import add_a2a_routes_to_fastapi
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Part,
    Task,
    TaskState,
    TaskStatus,
)
from fastapi import FastAPI

from agents.executor.graph import TriageTask, run_executor


class TriageAgentExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id
        context_id = context.context_id
        user_message = context.message
        if not user_message or not task_id or not context_id:
            return

        await event_queue.enqueue_event(
            Task(
                id=task_id,
                context_id=context_id,
                status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
                history=[user_message],
            )
        )

        payload = json.loads(context.get_user_input())
        result = await run_executor(TriageTask(**payload))

        updater = TaskUpdater(event_queue=event_queue, task_id=task_id, context_id=context_id)
        await updater.add_artifact(
            parts=[
                Part(
                    text=json.dumps(
                        {"status": result.status, "fields": result.fields, "note": result.note}
                    )
                )
            ],
            name="triage_result",
            last_chunk=True,
        )
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        return


def build_agent_card(base_url: str) -> AgentCard:
    return AgentCard(
        name="Executor Agent",
        description="Triages a GitHub issue into Linear backlog fields.",
        version="1.0.0",
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text"],
        default_output_modes=["text"],
        skills=[
            AgentSkill(
                id="triage",
                name="triage",
                description="Triage a single GitHub issue into a Linear backlog item.",
                tags=["triage"],
                input_modes=["text"],
                output_modes=["text"],
            )
        ],
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                protocol_version="1.0",
                url=f"{base_url}/a2a/jsonrpc",
            ),
        ],
    )


def build_app(base_url: str) -> FastAPI:
    agent_card = build_agent_card(base_url)
    request_handler = DefaultRequestHandler(
        agent_executor=TriageAgentExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )
    jsonrpc_routes = create_jsonrpc_routes(request_handler=request_handler, rpc_url="/a2a/jsonrpc")
    agent_card_routes = create_agent_card_routes(agent_card=agent_card)
    app = FastAPI()
    add_a2a_routes_to_fastapi(
        app, agent_card_routes=agent_card_routes, jsonrpc_routes=jsonrpc_routes
    )
    return app


if __name__ == "__main__":
    import uvicorn

    # Matches agents/planner/graph.py's EXECUTOR_BASE_URL.
    host, port = "127.0.0.1", 9000
    uvicorn.run(build_app(f"http://{host}:{port}"), host=host, port=port)
