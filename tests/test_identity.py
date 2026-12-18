from tests.conftest import call_tool


def test_valid_identities_across_roles(client):
    assert call_tool(client, "list_students", "ST001", "teen").json()["ok"] is True
    assert call_tool(client, "list_students", "P001", "parent").json()["ok"] is True
    assert call_tool(client, "list_students", "C01", "coach").json()["ok"] is True


def test_role_mismatch_rejected(client):
    cases = [
        ("P001", "coach"),
        ("P001", "teen"),
        ("ST001", "parent"),
        ("ST001", "coach"),
        ("C01", "parent"),
        ("C01", "teen"),
    ]
    for caller_id, role in cases:
        resp = call_tool(client, "list_students", caller_id, role)
        assert resp.status_code == 403
        body = resp.json()
        assert body["ok"] is False
        assert body["error"]["code"] == "forbidden"


def test_unknown_caller_id_rejected(client):
    for caller_id, role in [("ST999", "teen"), ("P999", "parent"), ("C99", "coach")]:
        resp = call_tool(client, "list_students", caller_id, role)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"


def test_invalid_role_and_malformed_envelopes(client):
    resp = call_tool(client, "list_students", "ST001", "admin")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_request"

    resp_empty = call_tool(client, "list_students", "   ", "teen")
    assert resp_empty.status_code == 400
    assert resp_empty.json()["error"]["code"] == "invalid_request"

    resp_extra = client.post(
        "/tools/list_students",
        json={"caller_id": "ST001", "role": "teen", "args": {}, "override": True},
    )
    assert resp_extra.status_code == 400
    assert resp_extra.json()["error"]["code"] == "invalid_request"
