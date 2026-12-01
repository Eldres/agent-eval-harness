"""Delete every Linear issue tagged with this CI run's commit SHA.

Queries the Linear GraphQL API directly (not through the connector
platform) by title substring `[ci:<run_tag>]`, so concurrent CI runs on
stacked PRs only ever delete their own run's items.
"""

import os
import sys

import httpx

LINEAR_API_URL = "https://api.linear.app/graphql"


def _graphql(api_key: str, query: str, variables: dict | None = None) -> dict:
    response = httpx.post(
        LINEAR_API_URL,
        headers={"Authorization": api_key, "Content-Type": "application/json"},
        json={"query": query, "variables": variables or {}},
        timeout=30.0,
    )
    response.raise_for_status()
    data = response.json()
    if "errors" in data:
        raise RuntimeError(f"Linear API error: {data['errors']}")
    return data["data"]


def find_tagged_issue_ids(api_key: str, run_tag: str) -> list[str]:
    tag = f"[ci:{run_tag}]"
    result = _graphql(
        api_key,
        """
        query($filter: IssueFilter) {
          issues(filter: $filter) {
            nodes { id title }
          }
        }
        """,
        {"filter": {"title": {"contains": tag}}},
    )
    return [issue["id"] for issue in result["issues"]["nodes"]]


def delete_issue(api_key: str, issue_id: str) -> bool:
    result = _graphql(
        api_key,
        "mutation($id: String!) { issueDelete(id: $id) { success } }",
        {"id": issue_id},
    )
    return result["issueDelete"]["success"]


def main() -> None:
    api_key = os.environ["LINEAR_API_KEY"]
    run_tag = os.environ["CI_RUN_TAG"]

    issue_ids = find_tagged_issue_ids(api_key, run_tag)
    print(f"Found {len(issue_ids)} item(s) tagged [ci:{run_tag}]")
    for issue_id in issue_ids:
        delete_issue(api_key, issue_id)
        print(f"Deleted {issue_id}")


if __name__ == "__main__":
    sys.exit(main())
