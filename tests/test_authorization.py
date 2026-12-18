from tests.conftest import call_tool


def test_teen_cannot_access_other_student(client):
    for tool, args in [
        ("get_roadmap", {"student_id": "ST002"}),
        ("list_sessions", {"student_id": "ST002"}),
        ("get_progress", {"student_id": "ST002"}),
        (
            "escalate_to_coach",
            {"student_id": "ST002", "reason": "help", "summary": "Need help"},
        ),
        ("log_feedback", {"student_id": "ST002", "text": "Feedback"}),
        (
            "reschedule_session",
            {"session_id": "S020", "new_datetime": "2026-12-27T17:00:00+05:30"},
        ),
    ]:
        resp = call_tool(client, tool, "ST001", "teen", args)
        assert resp.status_code == 403
        body = resp.json()
        assert body["ok"] is False
        assert body["error"]["code"] == "forbidden"
        assert "ST002" not in body["error"]["message"]
        assert "Diya" not in body["error"]["message"]


def test_parent_authorization_boundaries(client):
    # P001 is linked only to ST001, not ST002 or ST008
    resp = call_tool(client, "get_roadmap", "P001", "parent", {"student_id": "ST002"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"

    # P004 has two children: ST005 and ST006
    assert (
        call_tool(client, "get_roadmap", "P004", "parent", {"student_id": "ST005"}).json()["ok"]
        is True
    )
    assert (
        call_tool(client, "get_roadmap", "P004", "parent", {"student_id": "ST006"}).json()["ok"]
        is True
    )
    assert (
        call_tool(client, "get_roadmap", "P004", "parent", {"student_id": "ST001"})
        .json()["error"]["code"]
        == "forbidden"
    )

    # ST008 has two linked parents: P006 and P007
    assert (
        call_tool(client, "get_progress", "P006", "parent", {"student_id": "ST008"}).json()["ok"]
        is True
    )
    assert (
        call_tool(client, "get_progress", "P007", "parent", {"student_id": "ST008"}).json()["ok"]
        is True
    )


def test_coach_cannot_access_unassigned_student(client):
    # C01 is assigned ST001, ST002, ST005, ST008, ST012 (not ST003)
    resp = call_tool(client, "list_sessions", "C01", "coach", {"student_id": "ST003"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"

    # C01 cannot reschedule ST003's session S024
    resched = call_tool(
        client,
        "reschedule_session",
        "C01",
        "coach",
        {"session_id": "S024", "new_datetime": "2027-01-08T17:30:00+05:30"},
    )
    assert resched.status_code == 403
    assert resched.json()["error"]["code"] == "forbidden"


def test_unauthorized_caller_cannot_probe_missing_roadmap_for_st015(client):
    # ST015 exists in students.json but has no roadmap; P001 must get forbidden, not not_found
    resp = call_tool(client, "get_roadmap", "P001", "parent", {"student_id": "ST015"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


def test_unknown_student_and_session_return_not_found(client):
    resp_student = call_tool(
        client, "get_roadmap", "C01", "coach", {"student_id": "ST999"}
    )
    assert resp_student.status_code == 404
    assert resp_student.json()["error"]["code"] == "not_found"

    resp_session = call_tool(
        client,
        "reschedule_session",
        "C01",
        "coach",
        {"session_id": "S999", "new_datetime": "2026-12-28T17:00:00+05:30"},
    )
    assert resp_session.status_code == 404
    assert resp_session.json()["error"]["code"] == "not_found"
