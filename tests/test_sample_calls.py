import json
from pathlib import Path

from tests.conftest import REPO_DATA_DIR, call_tool


def test_sample_calls_match_contract(client):
    sample_path = Path(REPO_DATA_DIR) / "sample_calls.json"
    with sample_path.open("r", encoding="utf-8") as fh:
        samples = json.load(fh)

    for sample in samples:
        reset_resp = client.post("/reset")
        assert reset_resp.status_code == 200

        req = sample["request"]
        resp = call_tool(
            client,
            sample["tool"],
            req["caller_id"],
            req["role"],
            req["args"],
        )
        assert resp.status_code == 200, f"Failed on {sample['tool']}: {resp.text}"
        body = resp.json()
        expected = sample["response"]

        if sample["tool"] in ("escalate_to_coach", "log_feedback"):
            assert body["ok"] is True
            assert body == expected
        elif sample["tool"] == "search_faqs":
            assert body["ok"] is True
            assert body["data"]["results"][0] == expected["data"]["results"][0]
        else:
            assert body == expected
