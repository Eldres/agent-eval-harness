import asyncio
import json
import socket
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
import uvicorn
from a2a.client import ClientConfig, create_client
from a2a.types import Message, Part, Role, SendMessageRequest

import agents.executor.a2a_server as a2a_server
from agents.executor.graph import TriageResult


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@asynccontextmanager
async def start_test_server():
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    app = a2a_server.build_app(base_url)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    serve_task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        yield base_url
    finally:
        server.should_exit = True
        await serve_task


@asynccontextmanager
async def a2a_client(base_url: str):
    client = await create_client(base_url, client_config=ClientConfig(streaming=False))
    try:
        yield client
    finally:
        await client.close()


async def test_a2a_server_handles_triage_task(monkeypatch):
    mock_run_executor = AsyncMock(
        return_value=TriageResult(status="completed", fields={"title": "x"}, note=None)
    )
    monkeypatch.setattr(a2a_server, "run_executor", mock_run_executor)

    async with start_test_server() as base_url:
        async with a2a_client(base_url) as client:
            message = Message(
                message_id="test-msg-1",
                role=Role.ROLE_USER,
                parts=[
                    Part(
                        text=json.dumps({"repo": "org/repo", "issue_id": 1, "team_id": "team1"})
                    )
                ],
            )
            request = SendMessageRequest(message=message)

            result = None
            async for response in client.send_message(request):
                if response.WhichOneof("payload") == "task":
                    for artifact in response.task.artifacts:
                        for part in artifact.parts:
                            result = json.loads(part.text)

            assert result["status"] == "completed"
