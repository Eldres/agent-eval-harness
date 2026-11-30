import os
from dataclasses import dataclass

import httpx
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

GITHUB_MCP_URL = os.environ.get("GITHUB_MCP_URL", "http://localhost:8001/mcp")
LINEAR_MCP_URL = os.environ.get("LINEAR_MCP_URL", "http://localhost:8002/mcp")


@dataclass
class Issue:
    title: str
    body: str


@dataclass
class BacklogItem:
    id: str
    fields: dict


async def vend_token(connector: str, scope: str) -> str:
    vending_url = os.environ["CONNECTOR_VENDING_URL"]
    async with httpx.AsyncClient() as http_client:
        response = await http_client.post(vending_url, json={"connector": connector, "scope": scope})
        response.raise_for_status()
        return response.json()["token"]


async def _call_tool(url: str, token: str, tool_name: str, arguments: dict) -> dict:
    http_client = httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"})
    transport = streamable_http_client(url, http_client=http_client)
    async with Client(transport) as client:
        result = await client.call_tool(tool_name, arguments)
        return result.content


async def fetch_issue(repo: str, issue_id: int) -> Issue:
    token = await vend_token(connector="github", scope="read")
    content = await _call_tool(GITHUB_MCP_URL, token, "fetch_issue", {"repo": repo, "issue_id": issue_id})
    return Issue(title=content["title"], body=content["body"])


async def create_backlog_item(team_id: str, fields: dict) -> BacklogItem:
    token = await vend_token(connector="linear", scope="write")
    content = await _call_tool(
        LINEAR_MCP_URL, token, "create_backlog_item", {"team_id": team_id, "fields": fields}
    )
    return BacklogItem(id=content.get("id", ""), fields=fields)
