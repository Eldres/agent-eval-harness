import json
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
    user_id = os.environ.get("VENDING_USER_ID", "u1")
    vend_api_key = os.environ["VEND_API_KEY"]
    async with httpx.AsyncClient() as http_client:
        response = await http_client.post(
            vending_url,
            json={"userId": user_id, "connector": connector, "scope": scope},
            headers={"Authorization": f"Bearer {vend_api_key}"},
        )
        response.raise_for_status()
        return response.json()["token"]


async def _call_tool(url: str, tool_name: str, arguments: dict):
    transport = streamable_http_client(url)
    async with Client(transport) as client:
        result = await client.call_tool(tool_name, arguments)
        text_block = result.content[0]
        return json.loads(text_block.text)


async def fetch_issue(repo: str, issue_id: int) -> Issue:
    token = await vend_token(connector="github", scope="read")
    issues = await _call_tool(
        GITHUB_MCP_URL, "list_open_issues", {"vendedToken": token, "repo": repo}
    )
    for issue in issues:
        if issue["number"] == issue_id:
            return Issue(title=issue["title"], body=issue["body"])
    raise ValueError(f"issue {issue_id} not found in {repo}")


async def create_backlog_item(team_id: str, fields: dict) -> BacklogItem:
    token = await vend_token(connector="linear", scope="write")
    tagged_fields = dict(fields)
    run_tag = os.environ.get("CI_RUN_TAG")
    if run_tag:
        tagged_fields["title"] = f"{tagged_fields['title']} [ci:{run_tag}]"
    content = await _call_tool(
        LINEAR_MCP_URL,
        "create_backlog_item",
        {"vendedToken": token, "teamId": team_id, "fields": tagged_fields},
    )
    return BacklogItem(id=content.get("id", ""), fields=tagged_fields)
