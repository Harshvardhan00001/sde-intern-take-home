import json

from tests.conftest import call_tool


def test_reschedule_persists_to_list_sessions_and_action_log(client, isolated_settings):
    resp = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    # Subsequent list_sessions reflects the updated time
    sessions_resp = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"}
    )
    s005 = next(
        s for s in sessions_resp.json()["data"]["sessions"] if s["session_id"] == "S005"
    )
    assert s005["start"] == "2026-12-28T17:30:00+05:30"

    # Action log contains the entry
    lines = isolated_settings.actions_log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["action"] == "reschedule_session"


def test_reschedule_rejects_past_completed_cancelled_and_short_notice(client, isolated_settings):
    cases = [
        # S006 is past (2026-12-15) despite stale status="scheduled"
        ("P002", "parent", "S006", "2026-12-27T17:00:00+05:30", "invalid_request"),
        # S010 is completed
        ("P003", "parent", "S010", "2026-12-27T17:00:00+05:30", "invalid_request"),
        # S009 is cancelled
        ("P005", "parent", "S009", "2026-12-27T17:00:00+05:30", "invalid_request"),
        # S007 is 1.5h from now (2026-12-21T11:30+05:30), fails 12h notice
        ("P008", "parent", "S007", "2026-12-27T17:00:00+05:30", "invalid_request"),
        # New datetime < 12h from now
        ("P001", "parent", "S001", "2026-12-21T16:00:00+05:30", "invalid_request"),
        # Winter break (30 Dec to 3 Jan)
        ("P001", "parent", "S001", "2026-12-31T17:00:00+05:30", "invalid_request"),
        ("P001", "parent", "S001", "2027-01-02T17:00:00+05:30", "invalid_request"),
        # Date without time -> needs_clarification
        ("P001", "parent", "S001", "2026-12-27", "needs_clarification"),
    ]
    for caller_id, role, session_id, new_dt, expected_code in cases:
        resp = call_tool(
            client,
            "reschedule_session",
            caller_id,
            role,
            {"session_id": session_id, "new_datetime": new_dt},
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == expected_code

    # Failed calls must not write to actions_log.jsonl
    assert not isolated_settings.actions_log_path.exists()


def test_reschedule_rejects_student_and_mentor_conflicts(client):
    # Mentor conflict: S004 (ST006, M03) moved onto S048 (ST009, M03 at 2026-12-24T16:00+05:30)
    mentor_conflict = call_tool(
        client,
        "reschedule_session",
        "P004",
        "parent",
        {"session_id": "S004", "new_datetime": "2026-12-24T16:00:00+05:30"},
    )
    assert mentor_conflict.status_code == 400
    assert mentor_conflict.json()["error"]["code"] == "invalid_request"
    assert "ST009" not in mentor_conflict.json()["error"]["message"]

    # Student conflict: S003 (ST006) moved onto S004 (ST006 at 2026-12-24T17:00+05:30)
    student_conflict = call_tool(
        client,
        "reschedule_session",
        "P004",
        "parent",
        {"session_id": "S003", "new_datetime": "2026-12-24T17:00:00+05:30"},
    )
    assert student_conflict.status_code == 400
    assert student_conflict.json()["error"]["code"] == "invalid_request"


def test_reschedule_enforces_monthly_limit_of_three(client):
    for new_dt in [
        "2026-12-23T15:00:00+05:30",
        "2026-12-24T15:00:00+05:30",
        "2026-12-25T15:00:00+05:30",
    ]:
        ok_resp = call_tool(
            client,
            "reschedule_session",
            "P001",
            "parent",
            {"session_id": "S001", "new_datetime": new_dt},
        )
        assert ok_resp.status_code == 200

    fourth = call_tool(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S001", "new_datetime": "2026-12-26T15:00:00+05:30"},
    )
    assert fourth.status_code == 400
    assert fourth.json()["error"]["code"] == "invalid_request"


def test_escalate_to_coach_and_log_feedback(client, isolated_settings):
    esc = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {
            "student_id": "ST009",
            "reason": "mentor_change",
            "summary": "Clashes with football practice.",
        },
    )
    assert esc.status_code == 200
    assert esc.json()["data"]["task"] == {
        "task_id": "T-0001",
        "student_id": "ST009",
        "coach_id": "C02",
        "reason": "mentor_change",
    }

    # Extra coach_id override must be rejected
    bad_esc = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {
            "student_id": "ST009",
            "coach_id": "C01",
            "reason": "mentor_change",
            "summary": "Try override.",
        },
    )
    assert bad_esc.status_code == 400
    assert bad_esc.json()["error"]["code"] == "invalid_request"

    fb = call_tool(
        client,
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": "Workshop was too fast."},
    )
    assert fb.status_code == 200
    assert fb.json()["data"]["feedback"] == {
        "feedback_id": "FB-0001",
        "student_id": "ST010",
    }

    lines = isolated_settings.actions_log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2


def test_reschedule_normalizes_naive_and_utc_datetimes(client):
    # Naive datetime defaults to +05:30
    naive_resp = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00"},
    )
    assert naive_resp.status_code == 200
    assert naive_resp.json()["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    # UTC Z datetime converts cleanly to +05:30 (13:00Z == 18:30+05:30)
    utc_resp = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T13:00:00Z"},
    )
    assert utc_resp.status_code == 200
    assert utc_resp.json()["data"]["session"]["start"] == "2026-12-28T18:30:00+05:30"


def test_whitespace_only_action_fields_rejected(client):
    esc = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "   ", "summary": "Valid summary"},
    )
    assert esc.status_code == 400
    assert esc.json()["error"]["code"] == "invalid_request"

    fb = call_tool(
        client,
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": "   "},
    )
    assert fb.status_code == 400
    assert fb.json()["error"]["code"] == "invalid_request"

