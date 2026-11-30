import asyncio
import json
import uuid

import httpx
from a2a.client import ClientConfig, create_client
from a2a.client.errors import A2AError
from a2a.types import Message, Part, Role, SendMessageRequest

from agents.executor.graph import TriageResult

DEFAULT_TIMEOUT_SECONDS = 10.0


class ExecutorA2AClient:
    """Wraps the A2A SDK's client with a fixed timeout and connection-error handling.

    A fixed timeout makes an unreachable executor fail fast instead of
    hanging; connection errors are converted into a TriageResult(status="error")
    rather than propagating as an exception.
    """

    def __init__(self, base_url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS):
        self.base_url = base_url
        self.timeout = timeout

    async def send_task(self, task: dict) -> TriageResult:
        try:
            async with asyncio.timeout(self.timeout):
                client = await create_client(
                    self.base_url, client_config=ClientConfig(streaming=False)
                )
                try:
                    result_payload = await self._send(client, task)
                finally:
                    await client.close()
        except (ConnectionError, OSError, TimeoutError, httpx.HTTPError, A2AError) as exc:
            return TriageResult(status="error", fields=None, note=f"executor unreachable: {exc}")

        if result_payload is None:
            return TriageResult(status="error", fields=None, note="executor returned no result")
        return TriageResult(
            status=result_payload["status"],
            fields=result_payload.get("fields"),
            note=result_payload.get("note"),
        )

    async def _send(self, client, task: dict) -> dict | None:
        message = Message(
            message_id=str(uuid.uuid4()),
            role=Role.ROLE_USER,
            parts=[Part(text=json.dumps(task))],
        )
        request = SendMessageRequest(message=message)
        result_payload = None
        async for response in client.send_message(request):
            if response.WhichOneof("payload") == "task":
                for artifact in response.task.artifacts:
                    for part in artifact.parts:
                        result_payload = json.loads(part.text)
        return result_payload
