- **Visual Architecture**

```mermaid
flowchart TD
    Client["Client / AI Assistant"]

    subgraph API["HTTP Transport & Error Mapping (app/main.py, app/api/routes.py)"]
        Health["GET /health"]
        ListTools["GET /tools"]
        ExecTool["POST /tools/{tool_name} (ToolExecutionRequest)"]
        ResetEnv["POST /reset"]
        Envelope["success_response / error_response (app/core/response.py, errors.py)"]
    end

    subgraph SecurityRegistry["Security & Tool Registry"]
        Identity["verify_identity (app/security/identity.py)"]
        Registry["ToolRegistry & TOOL_DEFINITIONS (app/registry/)"]
        ArgSchema["StrictArgsModel Validation (app/schemas/requests.py)"]
        Authz["authorize_student_access / authorize_session_access (app/security/authorization.py)"]
    end

    subgraph ToolsServices["Tool Handlers & Domain Services"]
        ReadHandlers["Read Handlers: students, roadmap, sessions, progress, faqs (app/tools/)"]
        ReadServices["Read Services: student, roadmap, session, progress, faq (app/services/)"]
        ActionHandlers["Action Handlers: reschedule, escalation, feedback (app/tools/)"]
        ActionService["Action Service (app/services/action_service.py)"]
        DateUtils["IST Datetime & Holiday Utils (app/utils/datetime_utils.py)"]
    end

    subgraph Persistence["Repositories & Storage (threading.RLock)"]
        JsonRepo["JsonRepository (atomic write & reset)"]
        ActionRepo["ActionRepository (JSONL log)"]
        SeedData[("data/*.json (immutable seed)")]
        RuntimeData[("storage/runtime_data/*.json")]
        ActionLog[("actions_log.jsonl")]
    end

    Client --> Health
    Client --> ListTools
    Client --> ExecTool
    Client --> ResetEnv

    ListTools --> Registry
    ExecTool --> Identity
    Identity --> Registry
    Registry --> ArgSchema
    ArgSchema --> ReadHandlers
    ArgSchema --> ActionHandlers

    ReadHandlers --> ReadServices
    ActionHandlers --> ActionService

    ReadServices --> Authz
    ActionService --> Authz
    ReadServices --> DateUtils
    ActionService --> DateUtils

    Identity --> JsonRepo
    Authz --> JsonRepo
    ReadServices --> JsonRepo
    ActionService --> JsonRepo
    ActionService --> ActionRepo

    ResetEnv --> JsonRepo
    ResetEnv --> ActionRepo

    SeedData -. "lazy copy & reset" .-> JsonRepo
    JsonRepo --> RuntimeData
    ActionRepo --> ActionLog

    Health --> Envelope
    ExecTool --> Envelope
    ResetEnv --> Envelope
```

- **System Overview**
  - FastAPI HTTP service (`Alcovia AI Assistant Tool Layer`, `1.0.0`) defined in `app/main.py` (`create_app`) providing an authorized, deterministic tool-execution layer over synthetic JSON operations datasets.
  - Core stack (`requirements.txt`): `fastapi>=0.115.0`, `pydantic>=2.0.0`, `uvicorn>=0.30.0`, `pytest>=8.0.0`, `httpx>=0.27.0`.
  - Standardized response envelopes (`app/core/response.py`):
    - Success: `{"ok": true, "data": ...}` via `success_response`.
    - Error: `{"ok": false, "error": {"code": ..., "message": ...}}` via `error_response`.

- **Directory & Layer Layout**
  - `app/main.py`: application factory (`create_app`), `app.state` wiring, global exception handlers, and router mounting.
  - `app/api/`: HTTP transport layer (`routes.py` and `dependencies.py`).
  - `app/core/`: configuration (`config.py`), domain error definitions (`errors.py`), and response envelopes (`response.py`).
  - `app/security/`: caller identity verification (`identity.py`) and role-based ownership authorization (`authorization.py`).
  - `app/schemas/`: Pydantic request envelope (`common.py`) and strict per-tool argument models (`requests.py`).
  - `app/registry/`: single-source-of-truth tool metadata (`tool_definitions.py`) and runtime dispatch/schema registry (`tool_registry.py`).
  - `app/tools/`: thin handler adapters bridging `ToolRegistry` to domain services (`students.py`, `roadmap.py`, `sessions.py`, `progress.py`, `faqs.py`, `reschedule.py`, `escalation.py`, `feedback.py`).
  - `app/services/`: business logic, query scoring, filtering, projections, and constraint enforcement (`student_service.py`, `roadmap_service.py`, `session_service.py`, `progress_service.py`, `faq_service.py`, `action_service.py`).
  - `app/repositories/`: thread-safe persistence over isolated runtime JSON datasets (`json_repository.py`) and append-only JSONL action logs (`action_repository.py`).
  - `app/utils/`: IST (`+05:30`) datetime parsing, flexible dataset date parsing, and winter break checks (`datetime_utils.py`).
  - `data/`: immutable seed JSON datasets (`students.json`, `parents.json`, `coaches.json`, `roadmaps.json`, `sessions.json`, `progress_logs.json`, `faqs.json`, `meta.json`, plus `sample_calls.json`).
  - `storage/runtime_data/` and `actions_log.jsonl`: mutable runtime state isolated from `data/`.
  - `tests/`: isolated integration/unit test suite (`conftest.py` and 6 test modules).

- **HTTP Transport & Request Lifecycle (`app/api/`, `app/main.py`)**
  - `app/api/dependencies.py` retrieves `JsonRepository`, `ActionRepository`, and `ToolRegistry` instances stored on `app.state`.
  - Endpoints in `app/api/routes.py`:
    - `GET /health`: returns `success_response({"status": "healthy"})`.
    - `GET /tools`: returns `{"tools": registry.list_tools()}` containing each tool's `name`, `description`, and JSON Schema `parameters`.
    - `POST /tools/{tool_name}`: validates `ToolExecutionRequest`, verifies caller identity via `verify_identity` before tool lookup (preventing unauthenticated tool probing), dispatches through `ToolRegistry.execute`, and wraps the result in `success_response`.
    - `POST /reset`: acquires `json_repo.lock`, restores all runtime JSON files from `data/` via `json_repo.reset_data()`, and truncates `actions_log.jsonl` via `action_repo.clear_actions()`.
  - Global error mapping (`app/main.py`, `app/core/errors.py`):
    - `ToolError`: mapped to HTTP `403` (`forbidden`), `404` (`not_found`), `400` (`invalid_request`), or `400` (`needs_clarification`).
    - `RequestValidationError`: mapped to HTTP `400` (`invalid_request`).
    - `HTTPException`: mapped to `not_found` for HTTP `404`, `invalid_request` otherwise.
    - Unhandled `Exception`: mapped to HTTP `500` (`invalid_request`) with a generic error message.

- **Security, Identity & Data Privacy (`app/security/`)**
  - Authentication (`app/security/identity.py`):
    - `verify_identity` normalizes `caller_id` (`strip().upper()`) and checks existence in the dataset matching `Role` (`teen` -> `students.json`, `parent` -> `parents.json`, `coach` -> `coaches.json`).
    - Rejects empty IDs with `invalid_request` (`400`) and unknown or mismatched ID/role pairs with `forbidden` (`403`).
  - Authorization (`app/security/authorization.py`):
    - `can_access_student` enforces bidirectional relationship checks:
      - `teen`: `student_id == caller_id`.
      - `parent`: `student_id` in parent's `student_ids` and `caller_id` in student's `parent_ids`.
      - `coach`: `student_id` in coach's `student_ids` and `student.coach_id == caller_id`.
    - `authorize_student_access` raises `invalid_request` for blank IDs, `not_found` if the student record is missing, and `forbidden` if access is denied.
    - `authorize_session_access` resolves `session_id` (`not_found` if absent) and delegates ownership checks to `authorize_student_access`.
  - Privacy & output projection:
    - Services project response payloads to exclude internal/sensitive fields (`internal_note`, `mentor_id`, `logged_by`, and student `phone` / `parent_ids`).
    - `search_faqs` restricts entries with `audience != "all"` (internal coach policies) so only `coach` callers can see them.

- **Schemas & Tool Registry (`app/schemas/`, `app/registry/`)**
  - Request envelope (`app/schemas/common.py`): `ToolExecutionRequest` (`extra="forbid"`) requiring `caller_id`, `role` (`Role`: `teen`, `parent`, `coach`), and `args` dictionary.
  - Strict argument schemas (`app/schemas/requests.py`): `StrictArgsModel` (`extra="forbid"`, `populate_by_name=True`) subclassed by:
    - `ListStudentsArgs` (`name`)
    - `GetRoadmapArgs` (`student_id`)
    - `ListSessionsArgs` (`student_id`, `status`: `"upcoming" | "past" | None`)
    - `GetProgressArgs` (`student_id`, `from_date` aliased as `from`, `to_date` aliased as `to`)
    - `SearchFaqsArgs` (`query`)
    - `RescheduleSessionArgs` (`session_id`, `new_datetime`)
    - `EscalateToCoachArgs` (`student_id`, `reason`, `summary`)
    - `LogFeedbackArgs` (`student_id`, `text`)
  - Registry (`app/registry/tool_definitions.py`, `app/registry/tool_registry.py`):
    - `TOOL_DEFINITIONS` binds `name`, `description`, `args_model`, and `handler` in frozen `ToolDefinition` objects.
    - `ToolRegistry` generates JSON Schemas (`model_json_schema(by_alias=True)`) for `GET /tools` and validates `raw_args` via `model_validate` before invoking the handler.

- **Tools & Domain Services (`app/tools/`, `app/services/`, `app/utils/`)**
  - Read tools:
    - `list_students` (`student_service.py`): returns authorized students from `get_accessible_students`, normalizes whitespace in names, and applies optional case-insensitive substring filtering.
    - `get_roadmap` (`roadmap_service.py`): authorizes student access and returns `student_id`, `updated_at`, and `goals` (`not_found` if no roadmap exists yet).
    - `list_sessions` (`session_service.py`): compares normalized IST timestamps against `meta.json["now"]` to filter `upcoming` (`start >= now` and `status == "scheduled"`) or `past` (`start < now` or `status == "completed"`), sorts by `(start, session_id)`, and projects family-safe fields.
    - `get_progress` (`progress_service.py`): validates optional `YYYY-MM-DD` `from`/`to` bounds (`from <= to`), parses mixed dataset dates (`YYYY-MM-DD` or `DD/MM/YYYY`), and returns entries sorted by `(date, log_id)`.
    - `search_faqs` (`faq_service.py`): filters by caller audience, deduplicates by keeping the newest `updated_at` per normalized question, tokenizes with stopwords and `_CANONICAL_TERMS` normalization, ranks with IDF-weighted question/answer scoring plus exact-phrase bonus and multi-token coverage cutoff, and returns up to 5 results (or `[]`).
  - Mutation & logging tools (`action_service.py`, synchronized under `json_repo.lock`):
    - `reschedule_session`: enforces `status == "scheduled"`, `current_start > now`, >= 12 hours notice (`MIN_RESCHEDULE_NOTICE`) before both current and new times, no winter break (`30 Dec`–`3 Jan` via `is_winter_break`), <= 3 reschedules per student per month (`MAX_RESCHEDULES_PER_MONTH`), and no student or mentor time-interval conflicts; atomically updates `sessions.json` and appends a `reschedule_session` entry to `actions_log.jsonl`.
    - `escalate_to_coach`: validates non-empty `reason` and `summary`, resolves `coach_id` from the student record, allocates sequential `T-XXXX` ID, and appends an `escalate_to_coach` entry.
    - `log_feedback`: validates non-empty `text`, allocates sequential `FB-XXXX` ID, and appends a `log_feedback` entry.
  - Datetime utilities (`app/utils/datetime_utils.py`):
    - `parse_iso_datetime` normalizes timestamps to `IST` (`+05:30`) and raises `needs_clarification` (`400`) when given a date-only `YYYY-MM-DD` string.
    - `parse_iso_date_strict`, `parse_date_flexible`, and `is_winter_break` centralize date validation and holiday rules.

- **Configuration, Persistence & Concurrency (`app/core/config.py`, `app/repositories/`)**
  - `Settings.from_env()` resolves `data_dir` (`ALCOVIA_DATA_DIR`), `runtime_data_dir` (`ALCOVIA_RUNTIME_DATA_DIR`), and `actions_log_path` (`ALCOVIA_ACTIONS_LOG_PATH`).
  - `JsonRepository` (`app/repositories/json_repository.py`):
    - Lazily copies seed files from `data/` to `storage/runtime_data/` so source datasets remain untouched.
    - Serializes concurrent access with a re-entrant `threading.RLock`.
    - Performs atomic writes and resets using `tempfile.mkstemp` in `runtime_data_dir` followed by `os.replace`.
    - Deduplicates `sessions.json` records by `session_id` in `read_sessions()`.
  - `ActionRepository` (`app/repositories/action_repository.py`):
    - Shares `json_repo.lock` for thread-safe reads, line-delimited JSON appends, monthly reschedule counts, sequential ID generation, and log clearing on reset.

- **Testing Architecture (`tests/`, `pytest.ini`)**
  - `pytest.ini` configures `pythonpath = .`.
  - `tests/conftest.py` provides `isolated_settings` (pointing `runtime_data_dir` and `actions_log_path` to pytest `tmp_path` while reading seed `data/`) and a FastAPI `TestClient` fixture (`client`) plus `call_tool` helper.
  - Coverage modules: `test_identity.py`, `test_authorization.py`, `test_read_tools.py`, `test_action_tools.py`, `test_tool_registry_and_reset.py`, and `test_sample_calls.py`.
