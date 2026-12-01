from unittest.mock import MagicMock

import pytest

import eval.teardown as teardown


@pytest.fixture
def mock_post(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(teardown.httpx, "post", mock)
    return mock


def _response(json_body):
    resp = MagicMock()
    resp.json.return_value = json_body
    resp.raise_for_status.return_value = None
    return resp


def test_find_tagged_issue_ids_filters_by_title_substring(mock_post):
    mock_post.return_value = _response(
        {"data": {"issues": {"nodes": [{"id": "i1", "title": "x [ci:abc123]"}]}}}
    )

    ids = teardown.find_tagged_issue_ids("fake-key", "abc123")

    assert ids == ["i1"]
    sent = mock_post.call_args.kwargs["json"]
    assert sent["variables"]["filter"]["title"]["contains"] == "[ci:abc123]"


def test_delete_issue_returns_success_flag(mock_post):
    mock_post.return_value = _response({"data": {"issueDelete": {"success": True}}})

    assert teardown.delete_issue("fake-key", "i1") is True


def test_graphql_raises_on_api_errors(mock_post):
    mock_post.return_value = _response({"errors": [{"message": "bad request"}]})

    with pytest.raises(RuntimeError, match="bad request"):
        teardown.find_tagged_issue_ids("fake-key", "abc123")
