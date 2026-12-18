from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


REPO_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture()
def isolated_settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=REPO_DATA_DIR,
        runtime_data_dir=tmp_path / "runtime_data",
        actions_log_path=tmp_path / "actions_log.jsonl",
    )


@pytest.fixture()
def client(isolated_settings: Settings) -> TestClient:
    app = create_app(isolated_settings)
    return TestClient(app)


def call_tool(
    client: TestClient,
    tool_name: str,
    caller_id: str,
    role: str,
    args: dict | None = None,
):
    return client.post(
        f"/tools/{tool_name}",
        json={
            "caller_id": caller_id,
            "role": role,
            "args": args if args is not None else {},
        },
    )
