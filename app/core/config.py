import os
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent.parent


@dataclass
class Settings:
    """Application filesystem paths resolved relative to the repository root."""

    data_dir: Path
    runtime_data_dir: Path
    actions_log_path: Path

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.getenv("ALCOVIA_DATA_DIR", BASE_DIR / "data"))
        runtime_data_dir = Path(
            os.getenv("ALCOVIA_RUNTIME_DATA_DIR", BASE_DIR / "storage" / "runtime_data")
        )
        actions_log_path = Path(
            os.getenv("ALCOVIA_ACTIONS_LOG_PATH", BASE_DIR / "actions_log.jsonl")
        )
        return cls(
            data_dir=data_dir,
            runtime_data_dir=runtime_data_dir,
            actions_log_path=actions_log_path,
        )
