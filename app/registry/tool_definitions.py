from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel

from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.schemas.requests import (
    EscalateToCoachArgs,
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
    SearchFaqsArgs,
)
from app.services import (
    action_service,
    faq_service,
    progress_service,
    roadmap_service,
    session_service,
    student_service,
)

ToolHandler = Callable[
    [CallerContext, Any, JsonRepository, ActionRepository], dict[str, Any]
]


@dataclass(frozen=True)
class ToolDefinition:
    """Single-source-of-truth definition for a registered assistant tool."""

    name: str
    description: str
    args_model: type[BaseModel]
    handler: ToolHandler

    def json_schema(self) -> dict[str, Any]:
        """Return a clean JSON Schema object for the tool's arguments."""
        raw = self.args_model.model_json_schema(by_alias=True)
        raw.pop("title", None)
        return raw


TOOL_DEFINITIONS: tuple[ToolDefinition, ...] = (
    ToolDefinition(
        name="list_students",
        description=(
            "List the students that the authenticated caller is authorized to access. "
            "Use this first when a parent or coach refers to a student by name or when you need a valid student_id "
            "before calling student-specific tools. Optionally pass 'name' for a case-insensitive substring filter. "
            "Returns student_id, name, grade, coach_id, and status (active/paused). "
            "Errors: 'forbidden' if caller identity/role verification fails; 'invalid_request' for malformed arguments."
        ),
        args_model=ListStudentsArgs,
        handler=lambda caller, args, json_repo, _action_repo: student_service.list_students(
            caller, args.name, json_repo
        ),
    ),
    ToolDefinition(
        name="get_roadmap",
        description=(
            "Retrieve a student's personal roadmap containing goals, milestones, statuses (done, in_progress, not_started), "
            "and due dates. Requires 'student_id'. Only accessible to the student themselves, their linked parent(s), "
            "or their assigned coach. Note that newly onboarded students may not have a roadmap created yet. "
            "Errors: 'not_found' if the student does not exist or has no roadmap yet; 'forbidden' if the caller "
            "is not authorized for that student; 'invalid_request' for missing or invalid arguments."
        ),
        args_model=GetRoadmapArgs,
        handler=lambda caller, args, json_repo, _action_repo: roadmap_service.get_roadmap(
            caller, args.student_id, json_repo
        ),
    ),
    ToolDefinition(
        name="list_sessions",
        description=(
            "List mentoring sessions for a specific student, sorted earliest-first by start time. "
            "Requires 'student_id'. Optional 'status' accepts 'upcoming' (scheduled future sessions), "
            "'past' (completed or past-dated sessions), or omit to return all sessions including cancelled ones. "
            "Time comparisons use the program reference clock (Asia/Kolkata). Internal mentor notes are never exposed. "
            "Errors: 'not_found' if the student does not exist; 'forbidden' if unauthorized; "
            "'invalid_request' if 'status' is not 'upcoming' or 'past'."
        ),
        args_model=ListSessionsArgs,
        handler=lambda caller, args, json_repo, _action_repo: session_service.list_sessions(
            caller, args.student_id, args.status, json_repo
        ),
    ),
    ToolDefinition(
        name="get_progress",
        description=(
            "Retrieve dated progress log entries for a student, sorted earliest-first. "
            "Requires 'student_id'. Optional inclusive date bounds 'from' and 'to' must use YYYY-MM-DD format. "
            "Returns an empty list if no entries fall in the requested range. "
            "Errors: 'not_found' if the student does not exist; 'forbidden' if unauthorized; "
            "'invalid_request' if date formats are invalid or 'from' is after 'to'."
        ),
        args_model=GetProgressArgs,
        handler=lambda caller, args, json_repo, _action_repo: progress_service.get_progress(
            caller, args.student_id, args.from_date, args.to_date, json_repo
        ),
    ),
    ToolDefinition(
        name="search_faqs",
        description=(
            "Search Alcovia program FAQs using a natural-language question or keywords. "
            "Returns only verified, up-to-date FAQ entries relevant to the query (newer policy entries supersede older ones), "
            "and returns an empty list if the FAQ knowledge base does not answer the question—do not guess when results are empty. "
            "Internal coach-only policies are strictly hidden from teens and parents. "
            "Errors: 'forbidden' if caller verification fails; 'invalid_request' if 'query' is empty."
        ),
        args_model=SearchFaqsArgs,
        handler=lambda caller, args, json_repo, _action_repo: faq_service.search_faqs(
            caller, args.query, json_repo
        ),
    ),
    ToolDefinition(
        name="reschedule_session",
        description=(
            "Reschedule an existing upcoming mentoring session to a new date and time. "
            "Requires 'session_id' and 'new_datetime' in ISO-8601 format (defaults to Asia/Kolkata +05:30 if offset omitted). "
            "Enforces all program rules: caller must own/be linked/assigned to the session's student; completed, cancelled, "
            "or past sessions cannot be moved; at least 12 hours' notice is required before both the existing start time and the new time; "
            "no sessions may be scheduled during winter break (30 December to 3 January); maximum 3 reschedules per student per month; "
            "and no overlap with another scheduled session for the same student or mentor. "
            "Errors: 'not_found' if session_id does not exist; 'forbidden' if unauthorized; 'needs_clarification' if a date is given "
            "without a specific time; 'invalid_request' if any scheduling rule or format check fails."
        ),
        args_model=RescheduleSessionArgs,
        handler=lambda caller, args, json_repo, action_repo: action_service.reschedule_session(
            caller, args.session_id, args.new_datetime, json_repo, action_repo
        ),
    ),
    ToolDefinition(
        name="escalate_to_coach",
        description=(
            "Create an escalation task routed to the student's assigned guidance coach (for example, mentor change requests, "
            "programme pauses, or urgent support issues). Requires 'student_id', a short 'reason', and a 'summary'. "
            "The coach is always resolved automatically from the student's record and cannot be overridden. "
            "Logs the task without sending external notifications. "
            "Errors: 'not_found' if the student does not exist; 'forbidden' if unauthorized; "
            "'invalid_request' if required fields are empty or extra fields are passed."
        ),
        args_model=EscalateToCoachArgs,
        handler=lambda caller, args, json_repo, action_repo: action_service.escalate_to_coach(
            caller, args.student_id, args.reason, args.summary, json_repo, action_repo
        ),
    ),
    ToolDefinition(
        name="log_feedback",
        description=(
            "Record feedback or a complaint regarding a student's experience in the program. "
            "Requires 'student_id' and 'text'. Logs the feedback persistently without sending external notifications. "
            "Errors: 'not_found' if the student does not exist; 'forbidden' if unauthorized; "
            "'invalid_request' if 'text' is empty."
        ),
        args_model=LogFeedbackArgs,
        handler=lambda caller, args, json_repo, action_repo: action_service.log_feedback(
            caller, args.student_id, args.text, json_repo, action_repo
        ),
    ),
)
