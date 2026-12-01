"""Seed the dedicated demo GitHub repo with one issue per golden-dataset scenario.

Issues are created in dataset order so GitHub's sequential issue numbering
(1, 2, 3, ...) lines up with `eval/run_eval.py`'s `issue_ids = range(1, len(scenarios) + 1)`.
Run against an empty repo only; re-running against a non-empty repo will
create duplicates.
"""

import json
import subprocess
import sys
from pathlib import Path

DEMO_REPO = "Eldres/agent-eval-harness-demo"
DATASET_PATH = Path(__file__).resolve().parent.parent / "eval" / "golden_dataset.json"


def create_issue(repo: str, title: str, body: str) -> None:
    subprocess.run(
        ["gh", "issue", "create", "--repo", repo, "--title", title, "--body", body],
        check=True,
    )


def main() -> None:
    scenarios = json.loads(DATASET_PATH.read_text())
    for scenario in scenarios:
        create_issue(DEMO_REPO, scenario["issue_title"], scenario["issue_body"])
        print(f"Created issue for scenario {scenario['id']}: {scenario['issue_title']}")
    print(f"Seeded {len(scenarios)} issues into {DEMO_REPO}")


if __name__ == "__main__":
    sys.exit(main())
