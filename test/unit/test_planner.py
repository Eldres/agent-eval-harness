import socket
from unittest.mock import AsyncMock

import pytest

import agents.planner.graph as planner_graph
from agents.executor.graph import TriageResult
from agents.planner.a2a_client import ExecutorA2AClient
from agents.planner.graph import run_planner


def _dead_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def mock_a2a_client(monkeypatch):
    mock = AsyncMock()
    mock.send_task = AsyncMock()
    monkeypatch.setattr(planner_graph, "_build_client", lambda: mock)
    return mock


async def test_dispatches_one_task_per_issue(mock_a2a_client):
    mock_a2a_client.send_task.side_effect = [
        TriageResult(status="completed", fields={}, note=None)
    ] * 3
    results = await run_planner("org/repo", "team1", [1, 2, 3])
    assert len(results) == 3
    assert mock_a2a_client.send_task.call_count == 3


async def test_unreachable_executor_produces_error_result_not_hang(mock_a2a_client):
    mock_a2a_client.send_task.side_effect = ConnectionError("unreachable")
    results = await run_planner("org/repo", "team1", [1])
    assert results[0].status == "error"
    assert "unreachable" in results[0].note


async def test_real_client_returns_error_on_refused_connection():
    client = ExecutorA2AClient(f"http://127.0.0.1:{_dead_port()}", timeout=2.0)
    result = await client.send_task({"repo": "org/repo", "issue_id": 1, "team_id": "team1"})
    assert result.status == "error"
