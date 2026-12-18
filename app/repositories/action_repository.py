import json
from pathlib import Path
from typing import Any

from app.repositories.json_repository import JsonRepository


class ActionRepository:
    """Thread-safe JSONL action log repository."""

    def __init__(self, json_repo: JsonRepository) -> None:
        self._json_repo = json_repo
        self._log_path: Path = json_repo.settings.actions_log_path

    def read_actions(self) -> list[dict[str, Any]]:
        with self._json_repo.lock:
            if not self._log_path.exists():
                return []
            actions: list[dict[str, Any]] = []
            with self._log_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    stripped = line.strip()
                    if stripped:
                        actions.append(json.loads(stripped))
            return actions

    def append_action(self, record: dict[str, Any]) -> None:
        with self._json_repo.lock:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                fh.flush()

    def count_reschedules_in_month(
        self, student_id: str, year: int, month: int
    ) -> int:
        prefix = f"{year:04d}-{month:02d}"
        with self._json_repo.lock:
            return sum(
                1
                for entry in self.read_actions()
                if entry.get("action") == "reschedule_session"
                and entry.get("student_id") == student_id
                and str(entry.get("timestamp", "")).startswith(prefix)
            )

    def next_sequence_id(self, action_type: str, prefix: str) -> str:
        with self._json_repo.lock:
            count = sum(
                1
                for entry in self.read_actions()
                if entry.get("action") == action_type
            )
            return f"{prefix}-{count + 1:04d}"

    def clear_actions(self) -> None:
        with self._json_repo.lock:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_path.write_text("", encoding="utf-8")
