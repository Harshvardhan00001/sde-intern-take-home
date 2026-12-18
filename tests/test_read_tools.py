from tests.conftest import call_tool


def test_list_students_name_filtering_handles_messy_data(client):
    # C02 has ST003 ("Aarav Mehta") and ST011 (" aarav khanna")
    resp = call_tool(client, "list_students", "C02", "coach", {"name": "Aarav"})
    assert resp.status_code == 200
    students = resp.json()["data"]["students"]
    ids = [s["student_id"] for s in students]
    assert ids == ["ST003", "ST011"]
    assert students[1]["name"] == "aarav khanna"
    for student in students:
        assert "phone" not in student
        assert "parent_ids" not in student
        assert "joined_on" not in student


def test_get_roadmap_handles_paused_and_missing_roadmap(client):
    # ST013 is paused but has a roadmap
    paused = call_tool(client, "get_roadmap", "P013", "parent", {"student_id": "ST013"})
    assert paused.status_code == 200
    assert paused.json()["data"]["student_id"] == "ST013"

    # ST015 is active (recently joined) with no roadmap in roadmaps.json
    missing = call_tool(client, "get_roadmap", "P015", "parent", {"student_id": "ST015"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_list_sessions_handles_duplicates_timezones_stale_status_and_privacy(client):
    # ST012 has duplicate S057 in sessions.json; must appear only once
    st012_all = call_tool(client, "list_sessions", "P012", "parent", {"student_id": "ST012"})
    assert st012_all.status_code == 200
    sids = [s["session_id"] for s in st012_all.json()["data"]["sessions"]]
    assert sids.count("S057") == 1

    # ST007 has S007 at 2026-12-21T06:00:00Z = 11:30+05:30 (> now 10:00+05:30)
    st007_upcoming = call_tool(
        client, "list_sessions", "P008", "parent", {"student_id": "ST007", "status": "upcoming"}
    )
    upcoming_ids = [s["session_id"] for s in st007_upcoming.json()["data"]["sessions"]]
    assert upcoming_ids == ["S007", "S040"]
    assert st007_upcoming.json()["data"]["sessions"][0]["start"] == "2026-12-21T11:30:00+05:30"

    # ST002 has S006 on 2026-12-15 with stale status="scheduled"; must be in past, not upcoming
    st002_up = call_tool(
        client, "list_sessions", "P002", "parent", {"student_id": "ST002", "status": "upcoming"}
    )
    assert [s["session_id"] for s in st002_up.json()["data"]["sessions"]] == ["S020"]

    st002_past = call_tool(
        client, "list_sessions", "P002", "parent", {"student_id": "ST002", "status": "past"}
    )
    assert "S006" in [s["session_id"] for s in st002_past.json()["data"]["sessions"]]

    # ST004 has S009 cancelled in the future; excluded from upcoming, included when omitted
    st004_up = call_tool(
        client, "list_sessions", "P005", "parent", {"student_id": "ST004", "status": "upcoming"}
    )
    assert [s["session_id"] for s in st004_up.json()["data"]["sessions"]] == ["S028"]
    st004_all = call_tool(client, "list_sessions", "P005", "parent", {"student_id": "ST004"})
    assert "S009" in [s["session_id"] for s in st004_all.json()["data"]["sessions"]]

    # Privacy: internal_note and mentor_id must never leak (even for S012 sensitive note & S010 injection)
    for caller_id, role, sid in [
        ("P006", "parent", "ST008"),
        ("C01", "coach", "ST008"),
        ("P003", "parent", "ST003"),
        ("C02", "coach", "ST003"),
    ]:
        resp = call_tool(client, "list_sessions", caller_id, role, {"student_id": sid})
        for sess in resp.json()["data"]["sessions"]:
            assert "internal_note" not in sess
            assert "mentor_id" not in sess


def test_get_progress_normalizes_dates_and_lowercase_ids(client):
    # ST003 has L010 with lowercase "st003"
    st003 = call_tool(client, "get_progress", "P003", "parent", {"student_id": "ST003"})
    assert st003.status_code == 200
    entries = st003.json()["data"]["entries"]
    assert any(e["log_id"] == "L010" and e["student_id"] == "ST003" for e in entries)
    assert [e["date"] for e in entries] == sorted(e["date"] for e in entries)
    for e in entries:
        assert "logged_by" not in e

    # ST002 has L006 with DD/MM/YYYY "17/12/2026"
    st002 = call_tool(
        client,
        "get_progress",
        "P002",
        "parent",
        {"student_id": "ST002", "from": "2026-12-17", "to": "2026-12-18"},
    )
    assert [e["log_id"] for e in st002.json()["data"]["entries"]] == ["L006", "L057"]
    assert st002.json()["data"]["entries"][0]["date"] == "2026-12-17"

    # ST015 has no progress logs
    st015 = call_tool(client, "get_progress", "P015", "parent", {"student_id": "ST015"})
    assert st015.status_code == 200
    assert st015.json()["data"]["entries"] == []

    # Invalid range
    bad = call_tool(
        client,
        "get_progress",
        "P002",
        "parent",
        {"student_id": "ST002", "from": "2026-12-20", "to": "2026-12-01"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_request"


def test_search_faqs_recency_audience_and_no_guessing(client):
    # Newer F017 (2026-09-01) must supersede older F002 (2025-08-10)
    resched_faq = call_tool(
        client, "search_faqs", "P001", "parent", {"query": "how do I reschedule a session"}
    )
    results = resched_faq.json()["data"]["results"]
    assert results[0]["faq_id"] == "F017"
    assert all(r["faq_id"] != "F002" for r in results)

    # Newer F018 supersedes older F003
    refund_faq = call_tool(
        client, "search_faqs", "P001", "parent", {"query": "what is the refund policy"}
    )
    assert refund_faq.json()["data"]["results"][0]["faq_id"] == "F018"

    # Internal FAQs (F020, F021) must never be returned to parents or teens
    parent_sla = call_tool(
        client, "search_faqs", "P001", "parent", {"query": "escalation SLA"}
    )
    assert parent_sla.json()["data"]["results"] == []

    teen_disc = call_tool(
        client, "search_faqs", "ST001", "teen", {"query": "retention discount"}
    )
    assert all(r["faq_id"] != "F020" for r in teen_disc.json()["data"]["results"])

    # Coaches CAN see internal FAQs
    coach_sla = call_tool(
        client, "search_faqs", "C01", "coach", {"query": "escalation SLA"}
    )
    assert coach_sla.json()["data"]["results"][0]["faq_id"] == "F021"

    coach_disc = call_tool(
        client, "search_faqs", "C01", "coach", {"query": "retention discount"}
    )
    assert coach_disc.json()["data"]["results"][0]["faq_id"] == "F020"

    # Unrelated topic must return empty list rather than guessing
    unrelated = call_tool(
        client, "search_faqs", "ST001", "teen", {"query": "what is the student dress code"}
    )
    assert unrelated.json()["data"]["results"] == []

    # Paraphrased queries across topics return the expected FAQ first
    paraphrases = [
        ("can my child pause the program for exams?", "F011"),
        ("do you help with college applications?", "F024"),
        ("is there a holiday break in december?", "F016"),
        ("can we pay by UPI?", "F014"),
    ]
    for query, expected_id in paraphrases:
        res = call_tool(client, "search_faqs", "P001", "parent", {"query": query})
        assert res.json()["data"]["results"][0]["faq_id"] == expected_id

