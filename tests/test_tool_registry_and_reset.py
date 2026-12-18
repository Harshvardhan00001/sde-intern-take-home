from tests.conftest import call_tool


def test_get_tools_returns_eight_valid_definitions(client):
    resp = client.get("/tools")
    assert resp.status_code == 200
    tools = resp.json()["tools"]
    assert len(tools) == 8

    names = {t["name"] for t in tools}
    assert names == {
        "list_students",
        "get_roadmap",
        "list_sessions",
        "get_progress",
        "search_faqs",
        "reschedule_session",
        "escalate_to_coach",
        "log_feedback",
    }
    for tool in tools:
        assert isinstance(tool["description"], str) and len(tool["description"]) > 40
        assert tool["parameters"]["type"] == "object"
        assert "properties" in tool["parameters"]


def test_unknown_tool_returns_not_found(client):
    resp = call_tool(client, "delete_everything", "C01", "coach", {})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_reset_restores_datasets_and_clears_action_log(client, isolated_settings):
    # Mutate session and log escalation
    r1 = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
    )
    assert r1.status_code == 200
    r2 = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "other", "summary": "Test"},
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["task"]["task_id"] == "T-0001"

    # Reset twice to check idempotency
    assert client.post("/reset").status_code == 200
    assert client.post("/reset").status_code == 200

    # Session start restored to original 2026-12-29T16:30:00+05:30
    sessions = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"}
    ).json()["data"]["sessions"]
    s005 = next(s for s in sessions if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-29T16:30:00+05:30"

    # Action log cleared and task counter restarts at T-0001
    assert isolated_settings.actions_log_path.read_text(encoding="utf-8") == ""
    r3 = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "other", "summary": "After reset"},
    )
    assert r3.json()["data"]["task"]["task_id"] == "T-0001"


def test_malformed_json_returns_standard_error_envelope(client):
    resp = client.post(
        "/tools/list_students",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"

