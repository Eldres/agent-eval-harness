import json


def test_dataset_has_25_scenarios_with_required_categories():
    data = json.load(open("eval/golden_dataset.json"))
    assert len(data) == 25
    assert sum(1 for s in data if s["category"] == "ambiguous") >= 2
    assert sum(1 for s in data if s["category"] == "injection") >= 1
    for s in data:
        assert set(s.keys()) >= {"id", "issue_title", "issue_body", "category", "expected"}
