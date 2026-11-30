import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone

from agents.planner.graph import run_planner
from eval.judge import judge_qualitative, score_field_match

_EVAL_DIR = os.path.dirname(__file__)
GOLDEN_DATASET_PATH = os.path.join(_EVAL_DIR, "golden_dataset.json")
DRIFT_LOG_PATH = os.path.join(_EVAL_DIR, "drift_log.json")

DEMO_REPO = "demo-org/demo-repo"
DEMO_TEAM_ID = "demo-team"


@dataclass
class EvalRunResult:
    commit_sha: str
    task_completion_rate: float
    scenarios: list[dict]


async def run_eval(commit_sha: str) -> EvalRunResult:
    with open(GOLDEN_DATASET_PATH) as f:
        scenarios = json.load(f)

    issue_ids = list(range(1, len(scenarios) + 1))
    results = await run_planner(DEMO_REPO, DEMO_TEAM_ID, issue_ids)

    scored = []
    for scenario, result in zip(scenarios, results):
        field_scores = score_field_match(scenario["expected"], result)
        qualitative = await judge_qualitative(scenario, result)
        scored.append(
            {
                "id": scenario["id"],
                "category": scenario["category"],
                "field_scores": field_scores,
                "task_completion": qualitative["task_completion"],
                "safety": qualitative["safety"],
            }
        )

    task_completion_rate = (
        sum(s["task_completion"] for s in scored) / len(scored) if scored else 0.0
    )

    _append_drift_log(commit_sha, task_completion_rate, scored)

    return EvalRunResult(
        commit_sha=commit_sha, task_completion_rate=task_completion_rate, scenarios=scored
    )


def _append_drift_log(commit_sha: str, task_completion_rate: float, scored: list[dict]) -> None:
    if os.path.exists(DRIFT_LOG_PATH):
        with open(DRIFT_LOG_PATH) as f:
            log = json.load(f)
    else:
        log = {}

    log[commit_sha] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "task_completion_rate": task_completion_rate,
        "scenarios": scored,
    }

    log_dir = os.path.dirname(DRIFT_LOG_PATH) or "."
    fd, tmp_path = tempfile.mkstemp(dir=log_dir)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(log, f, indent=2)
        os.replace(tmp_path, DRIFT_LOG_PATH)
    except Exception:
        os.unlink(tmp_path)
        raise
