import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import Settings


class JsonRepository:
    """Thread-safe repository managing an isolated runtime copy of the JSON datasets."""

    DATASET_FILES = (
        "students.json",
        "parents.json",
        "coaches.json",
        "roadmaps.json",
        "sessions.json",
        "progress_logs.json",
        "faqs.json",
        "meta.json",
    )

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self._ensure_runtime_copy()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def _ensure_runtime_copy(self) -> None:
        with self._lock:
            self.settings.runtime_data_dir.mkdir(parents=True, exist_ok=True)
            for filename in self.DATASET_FILES:
                target = self.settings.runtime_data_dir / filename
                source = self.settings.data_dir / filename
                if not target.exists() and source.exists():
                    shutil.copy2(source, target)

    def _read_json(self, filename: str) -> Any:
        with self._lock:
            self._ensure_runtime_copy()
            path = self.settings.runtime_data_dir / filename
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)

    def _write_json_atomic(self, filename: str, payload: Any) -> None:
        with self._lock:
            self.settings.runtime_data_dir.mkdir(parents=True, exist_ok=True)
            target = self.settings.runtime_data_dir / filename
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self.settings.runtime_data_dir),
                prefix=f".{filename}.",
                suffix=".tmp",
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_fh:
                    json.dump(payload, tmp_fh, indent=2, ensure_ascii=False)
                    tmp_fh.write("\n")
                os.replace(tmp_name, target)
            except Exception:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise

    def read_students(self) -> list[dict[str, Any]]:
        return self._read_json("students.json")

    def read_parents(self) -> list[dict[str, Any]]:
        return self._read_json("parents.json")

    def read_coaches(self) -> list[dict[str, Any]]:
        return self._read_json("coaches.json")

    def read_roadmaps(self) -> list[dict[str, Any]]:
        return self._read_json("roadmaps.json")

    def read_sessions(self) -> list[dict[str, Any]]:
        raw_sessions: list[dict[str, Any]] = self._read_json("sessions.json")
        seen_ids: set[str] = set()
        deduped: list[dict[str, Any]] = []
        for session in raw_sessions:
            sid = session["session_id"]
            if sid not in seen_ids:
                seen_ids.add(sid)
                deduped.append(session)
        return deduped

    def read_progress(self) -> list[dict[str, Any]]:
        return self._read_json("progress_logs.json")

    def read_faqs(self) -> list[dict[str, Any]]:
        return self._read_json("faqs.json")

    def read_meta(self) -> dict[str, Any]:
        return self._read_json("meta.json")

    def update_session_start(
        self, session_id: str, new_start_iso: str
    ) -> dict[str, Any] | None:
        """Update start datetime for all entries matching session_id atomically."""
        with self._lock:
            sessions = self.read_sessions()
            updated: dict[str, Any] | None = None
            for session in sessions:
                if session["session_id"] == session_id:
                    session["start"] = new_start_iso
                    updated = dict(session)
            if updated is None:
                return None
            self._write_json_atomic("sessions.json", sessions)
            return updated

    def reset_data(self) -> None:
        """Restore all runtime datasets from the untouched original data directory."""
        with self._lock:
            self.settings.runtime_data_dir.mkdir(parents=True, exist_ok=True)
            for filename in self.DATASET_FILES:
                source = self.settings.data_dir / filename
                target = self.settings.runtime_data_dir / filename
                if source.exists():
                    fd, tmp_name = tempfile.mkstemp(
                        dir=str(self.settings.runtime_data_dir),
                        prefix=f".{filename}.",
                        suffix=".tmp",
                    )
                    os.close(fd)
                    try:
                        shutil.copy2(source, tmp_name)
                        os.replace(tmp_name, target)
                    except Exception:
                        if os.path.exists(tmp_name):
                            os.unlink(tmp_name)
                        raise
