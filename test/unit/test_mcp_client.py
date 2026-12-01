from unittest.mock import AsyncMock

import httpx
import pytest

import agents.executor.mcp_client as mcp_client


@pytest.fixture
def mock_vending(monkeypatch):
    mock = AsyncMock(return_value="fake-token")
    monkeypatch.setattr(mcp_client, "vend_token", mock)
    return mock


async def test_vend_token_includes_user_id_in_the_request_body(monkeypatch):
    monkeypatch.setenv("CONNECTOR_VENDING_URL", "https://example.com/vend")
    monkeypatch.setenv("VENDING_USER_ID", "eval-harness")
    monkeypatch.setenv("VEND_API_KEY", "test-vend-api-key")

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"token": "real-token"}

    class FakeAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers=None):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda: FakeAsyncClient())

    token = await mcp_client.vend_token(connector="linear", scope="write")

    assert token == "real-token"
    assert captured["json"] == {"userId": "eval-harness", "connector": "linear", "scope": "write"}


async def test_vend_token_sends_the_vend_api_key_as_a_bearer_header(monkeypatch):
    monkeypatch.setenv("CONNECTOR_VENDING_URL", "https://example.com/vend")
    monkeypatch.setenv("VEND_API_KEY", "test-vend-api-key")

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"token": "real-token"}

    class FakeAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers=None):
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda: FakeAsyncClient())

    await mcp_client.vend_token(connector="github", scope="read")

    assert captured["headers"] == {"Authorization": "Bearer test-vend-api-key"}


async def test_call_tool_parses_the_real_mcp_text_content_shape(monkeypatch):
    import json

    from mcp.types import CallToolResult, TextContent

    real_result = CallToolResult(
        content=[TextContent(type="text", text=json.dumps({"id": "i1", "title": "x"}))]
    )

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def call_tool(self, name, arguments):
            return real_result

    monkeypatch.setattr(mcp_client, "Client", lambda transport: FakeClient())
    monkeypatch.setattr(mcp_client, "streamable_http_client", lambda url: None)

    result = await mcp_client._call_tool("http://example.com", "some_tool", {})

    assert result == {"id": "i1", "title": "x"}


async def test_fetch_issue_requests_read_scoped_token_and_calls_the_real_tool_shape(
    mock_vending, monkeypatch
):
    mock_call_tool = AsyncMock(
        return_value=[
            {"number": 1, "title": "x", "body": "y"},
            {"number": 2, "title": "other", "body": "z"},
        ]
    )
    monkeypatch.setattr(mcp_client, "_call_tool", mock_call_tool)

    issue = await mcp_client.fetch_issue("org/repo", 1)

    mock_vending.assert_called_with(connector="github", scope="read")
    mock_call_tool.assert_called_once_with(
        mcp_client.GITHUB_MCP_URL,
        "list_open_issues",
        {"vendedToken": "fake-token", "repo": "org/repo"},
    )
    assert issue.title == "x"
    assert issue.body == "y"


async def test_create_backlog_item_requests_write_scoped_token_and_calls_the_real_tool_shape(
    mock_vending, monkeypatch
):
    mock_call_tool = AsyncMock(return_value={"id": "i1", "title": "x"})
    monkeypatch.setattr(mcp_client, "_call_tool", mock_call_tool)

    await mcp_client.create_backlog_item("team1", {"title": "x"})

    mock_vending.assert_called_with(connector="linear", scope="write")
    mock_call_tool.assert_called_once_with(
        mcp_client.LINEAR_MCP_URL,
        "create_backlog_item",
        {"vendedToken": "fake-token", "teamId": "team1", "fields": {"title": "x"}},
    )


async def test_create_backlog_item_tags_the_title_with_ci_run_tag_when_set(
    mock_vending, monkeypatch
):
    monkeypatch.setenv("CI_RUN_TAG", "abc123")
    mock_call_tool = AsyncMock(return_value={"id": "i1", "title": "x [ci:abc123]"})
    monkeypatch.setattr(mcp_client, "_call_tool", mock_call_tool)

    await mcp_client.create_backlog_item("team1", {"title": "x"})

    mock_call_tool.assert_called_once_with(
        mcp_client.LINEAR_MCP_URL,
        "create_backlog_item",
        {"vendedToken": "fake-token", "teamId": "team1", "fields": {"title": "x [ci:abc123]"}},
    )


async def test_create_backlog_item_does_not_tag_when_ci_run_tag_unset(
    mock_vending, monkeypatch
):
    monkeypatch.delenv("CI_RUN_TAG", raising=False)
    mock_call_tool = AsyncMock(return_value={"id": "i1", "title": "x"})
    monkeypatch.setattr(mcp_client, "_call_tool", mock_call_tool)

    await mcp_client.create_backlog_item("team1", {"title": "x"})

    mock_call_tool.assert_called_once_with(
        mcp_client.LINEAR_MCP_URL,
        "create_backlog_item",
        {"vendedToken": "fake-token", "teamId": "team1", "fields": {"title": "x"}},
    )
