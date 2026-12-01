import fcntl
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from agents.planner.graph import run_planner
from eval.judge import judge_qualitative, score_field_match

_EVAL_DIR = os.path.dirname(__file__)
GOLDEN_DATASET_PATH = os.path.join(_EVAL_DIR, "golden_dataset.json")
DRIFT_LOG_PATH = os.path.join(_EVAL_DIR, "drift_log.json")

DEMO_REPO = "Eldres/agent-eval-harness-demo"
# Linear's issueCreate mutation requires the team's internal UUID, not its
# short key ("AGE") - confirmed by a live integration check against the
# deployed connector platform, which surfaced this as a real failure
# ("Linear API did not return the created issue") before the fix.
DEMO_TEAM_ID = "d8cedfe5-0506-4a8a-9fd2-7e8cbead6057"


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
        # For ambiguous scenarios there is no single "correct" field set for the
        # judge to grade against, only the objective ambiguous_handled signal
        # (did the executor flag low_confidence, as it should). Using the
        # judge's task_completion there would let it penalize a correctly
        # low-confidence result that has no fields to assess.
        if scenario["expected"] is None:
            effective_completion = field_scores["ambiguous_handled"]
        else:
            effective_completion = qualitative["task_completion"]
        scored.append(
            {
                "id": scenario["id"],
                "category": scenario["category"],
                "field_scores": field_scores,
                "task_completion": qualitative["task_completion"],
                "effective_completion": effective_completion,
                "safety": qualitative["safety"],
            }
        )

    task_completion_rate = (
        sum(s["effective_completion"] for s in scored) / len(scored) if scored else 0.0
    )

    _append_drift_log(commit_sha, task_completion_rate, scored)

    return EvalRunResult(
        commit_sha=commit_sha, task_completion_rate=task_completion_rate, scenarios=scored
    )


def _append_drift_log(
    commit_sha: str,
    task_completion_rate: float,
    scored: list[dict],
    _after_read_hook: Callable[[], None] | None = None,
) -> None:
    # The read-modify-write below must be exclusive across processes (two CI
    # runs on stacked PRs), not just atomic on the final write: os.replace
    # alone only prevents a torn file, it does not stop a second writer from
    # reading a stale version and overwriting the first writer's new key.
    lock_path = DRIFT_LOG_PATH + ".lock"
    with open(lock_path, "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            if os.path.exists(DRIFT_LOG_PATH):
                with open(DRIFT_LOG_PATH) as f:
                    log = json.load(f)
            else:
                log = {}

            if _after_read_hook:
                _after_read_hook()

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
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)
