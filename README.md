# Alcovia — AI Assistant Tool Layer

FastAPI HTTP service exposing eight authorized, deterministic tools over Alcovia's synthetic operations datasets (`data/`).

## Run & Test

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run automated tests (uses isolated temp directories; `data/` is never modified):

```bash
pytest -v
```

Endpoints: `GET /tools`, `POST /tools/{tool_name}`, `POST /reset`, `GET /health`.

## What I Found in the Data

- **Reference clock (`meta.json`):** `now` is `2026-12-21T10:00:00+05:30` (`Asia/Kolkata`).
- **Students & relationships (`students.json`, `parents.json`, `coaches.json`):** `P004` links to two students (`ST005`, `ST006`), `ST008` has two parents (`P006`, `P007`), `ST011` has leading whitespace and lowercase (`" aarav khanna"`), `ST013` has `status: "paused"`, and newly joined `ST015` has no entry in `roadmaps.json` or `progress_logs.json`.
- **Sessions (`sessions.json`):** `S057` appears twice; `S007` and `S008` use UTC (`Z`) instead of `+05:30` (`S007` at `06:00Z` = `11:30+05:30`, 1.5 hours after `now`); `S006` is past (`2026-12-15`) with a stale `status: "scheduled"`; `S009` is future-dated and `cancelled`; `S010` contains a prompt-injection string in `internal_note`; and `S012` contains a sensitive family note in `internal_note`.
- **Progress (`progress_logs.json`):** Unsorted entries, lowercase `student_id` (`L010`: `"st003"`), mixed `DD/MM/YYYY` dates (`L006`, `L023`, `L042`), and `L057` (`ST002` prototype pending on `2026-12-18`) conflicts with `ST002-G1-M2` marked `done` in `roadmaps.json`.
- **FAQs (`faqs.json`):** `F020` and `F021` are `audience: "internal"`; `F017` (`2026-09-01`) supersedes `F002` (`2025-08-10`); `F018` (`2026-07-15`) supersedes `F003` (`2025-06-01`); `F016` specifies winter break (`30 Dec`–`3 Jan`).

## Assumptions & Design Decisions

- **Centralized auth & privacy:** Every tool verifies `caller_id` + `role` against the datasets (`forbidden` on mismatch/unknown caller) and checks student/session ownership before reading or writing. Output projections match `sample_calls.json` (`internal_note`, `mentor_id`, `logged_by`, and student `phone`/`parent_ids` are never returned).
- **Sessions & rescheduling rules:** `S057` is deduplicated; all timestamps normalize to `+05:30`. `upcoming` requires `start >= now` and `status == "scheduled"`; `past` includes `start < now` or `completed`. `reschedule_session` enforces `status == "scheduled"`, `start > now`, >= 12h notice before both existing and new times (latest FAQ `F017`), no winter break (`Dec 30`–`Jan 3`), <= 3 reschedules/month/student, and no student or mentor slot overlaps.
- **FAQs & missing data:** `search_faqs` hides `internal` FAQs from teens/parents, keeps the newest `updated_at` per question, and uses IDF-weighted token matching with a relevance cutoff (returning `[]` rather than guessing). `get_roadmap` for `ST015` returns `not_found` for authorized callers; `get_progress` returns `entries: []`.
- **Isolation & reset:** Mutations write atomically to `storage/runtime_data/` and `actions_log.jsonl` under an `RLock`, preserving `data/` untouched so `POST /reset` is deterministic and idempotent.
