from unittest.mock import AsyncMock

import pytest

import agents.executor.mcp_client as mcp_client


@pytest.fixture
def mock_vending(monkeypatch):
    mock = AsyncMock(return_value="fake-token")
    monkeypatch.setattr(mcp_client, "vend_token", mock)
    return mock


@pytest.fixture
def mock_mcp(monkeypatch):
    mock = AsyncMock(return_value={"title": "x", "body": "y"})
    monkeypatch.setattr(mcp_client, "_call_tool", mock)
    return mock


async def test_fetch_issue_requests_read_scoped_token(mock_mcp, mock_vending):
    await mcp_client.fetch_issue("org/repo", 1)
    mock_vending.assert_called_with(connector="github", scope="read")


async def test_create_backlog_item_requests_write_scoped_token(mock_mcp, mock_vending):
    await mcp_client.create_backlog_item("team1", {"title": "x"})
    mock_vending.assert_called_with(connector="linear", scope="write")
