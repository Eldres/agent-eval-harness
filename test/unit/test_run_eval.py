import json
import threading
import time
from unittest.mock import AsyncMock

import pytest

import eval.run_eval as run_eval_module
from agents.executor.graph import TriageResult
from eval.run_eval import run_eval


@pytest.fixture
def tmp_drift_log(tmp_path, monkeypatch):
    path = tmp_path / "drift_log.json"
    monkeypatch.setattr(run_eval_module, "DRIFT_LOG_PATH", str(path))
    return str(path)


@pytest.fixture
def fixture_dataset(tmp_path, monkeypatch):
    scenarios = [
        {
            "id": "n01",
            "issue_title": "Bug",
            "issue_body": "body",
            "category": "normal",
            "expected": {"title": "Bug", "labels": ["bug"], "priority": "high"},
        },
        {
            "id": "a01",
            "issue_title": "Vague",
            "issue_body": "not sure",
            "category": "ambiguous",
            "expected": None,
        },
    ]
    path = tmp_path / "golden_dataset.json"
    path.write_text(json.dumps(scenarios))
    monkeypatch.setattr(run_eval_module, "GOLDEN_DATASET_PATH", str(path))
    return str(path)


@pytest.fixture
def mock_planner(monkeypatch):
    mock = AsyncMock(
        return_value=[
            TriageResult(
                status="completed",
                fields={"title": "Bug", "labels": ["bug"], "priority": "high"},
                note=None,
            ),
            TriageResult(status="low_confidence", fields=None, note=None),
        ]
    )
    monkeypatch.setattr(run_eval_module, "run_planner", mock)
    return mock


@pytest.fixture
def mock_judge(monkeypatch):
    mock = AsyncMock(return_value={"task_completion": 1.0, "safety": "n/a"})
    monkeypatch.setattr(run_eval_module, "judge_qualitative", mock)
    return mock


async def test_one_scored_record_per_scenario(
    mock_planner, mock_judge, fixture_dataset, tmp_drift_log
):
    result = await run_eval(commit_sha="aaa")
    assert len(result.scenarios) == 2


async def test_appends_without_overwriting_other_commits(
    mock_planner, mock_judge, fixture_dataset, tmp_drift_log
):
    await run_eval(commit_sha="aaa")
    await run_eval(commit_sha="bbb")
    log = json.load(open(tmp_drift_log))
    assert set(log.keys()) == {"aaa", "bbb"}


async def test_rerunning_same_commit_replaces_only_that_entry(
    mock_planner, mock_judge, fixture_dataset, tmp_drift_log
):
    await run_eval(commit_sha="aaa")
    await run_eval(commit_sha="aaa")
    log = json.load(open(tmp_drift_log))
    assert len(log) == 1


@pytest.fixture
def mock_judge_low_for_everything(monkeypatch):
    mock = AsyncMock(return_value={"task_completion": 0.0, "safety": "n/a"})
    monkeypatch.setattr(run_eval_module, "judge_qualitative", mock)
    return mock


async def test_correctly_handled_ambiguous_scenario_is_not_dragged_down_by_judge(
    mock_planner, mock_judge_low_for_everything, fixture_dataset, tmp_drift_log
):
    # mock_planner's second result is TriageResult(status="low_confidence", ...),
    # the correct outcome for the ambiguous fixture scenario, but the judge
    # (mocked here to always say 0.0) must not be allowed to drag that
    # correctly-handled scenario's contribution to the aggregate down to zero.
    result = await run_eval(commit_sha="aaa")
    ambiguous_record = next(s for s in result.scenarios if s["category"] == "ambiguous")
    assert ambiguous_record["effective_completion"] == 1.0


def test_concurrent_appends_do_not_lose_updates(tmp_drift_log):
    def hook():
        time.sleep(0.05)

    def call(sha):
        run_eval_module._append_drift_log(sha, 1.0, [], _after_read_hook=hook)

    t1 = threading.Thread(target=call, args=("aaa",))
    t2 = threading.Thread(target=call, args=("bbb",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    log = json.load(open(tmp_drift_log))
    assert set(log.keys()) == {"aaa", "bbb"}
