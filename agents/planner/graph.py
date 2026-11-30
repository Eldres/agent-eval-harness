from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agents.executor.graph import TriageResult
from agents.planner.a2a_client import ExecutorA2AClient

EXECUTOR_BASE_URL = "http://127.0.0.1:9000"


class PlannerState(TypedDict):
    repo: str
    team_id: str
    issue_ids: list[int]
    results: list[TriageResult]


def _build_client() -> ExecutorA2AClient:
    return ExecutorA2AClient(EXECUTOR_BASE_URL)


def decompose(state: PlannerState) -> dict:
    return {}


async def dispatch(state: PlannerState) -> dict:
    client = _build_client()
    results = []
    for issue_id in state["issue_ids"]:
        try:
            result = await client.send_task(
                {"repo": state["repo"], "issue_id": issue_id, "team_id": state["team_id"]}
            )
        except Exception as exc:
            result = TriageResult(status="error", fields=None, note=f"executor unreachable: {exc}")
        results.append(result)
    return {"results": results}


def build_graph():
    graph = StateGraph(PlannerState)
    graph.add_node("decompose", decompose)
    graph.add_node("dispatch", dispatch)
    graph.add_edge(START, "decompose")
    graph.add_edge("decompose", "dispatch")
    graph.add_edge("dispatch", END)
    return graph.compile()


async def run_planner(repo: str, team_id: str, issue_ids: list[int]) -> list[TriageResult]:
    compiled = build_graph()
    result = await compiled.ainvoke(
        {"repo": repo, "team_id": team_id, "issue_ids": issue_ids, "results": []}
    )
    return result["results"]
