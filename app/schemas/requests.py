from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class StrictArgsModel(BaseModel):
    """Base model for tool argument schemas rejecting unknown fields."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ListStudentsArgs(StrictArgsModel):
    name: Optional[str] = Field(
        default=None,
        description="Optional case-insensitive student name substring filter.",
    )


class GetRoadmapArgs(StrictArgsModel):
    student_id: str = Field(
        ...,
        min_length=1,
        description="Target student ID (for example, 'ST001').",
    )


class ListSessionsArgs(StrictArgsModel):
    student_id: str = Field(
        ...,
        min_length=1,
        description="Target student ID (for example, 'ST001').",
    )
    status: Optional[Literal["upcoming", "past"]] = Field(
        default=None,
        description="Filter by 'upcoming', 'past', or omit to return all sessions.",
    )


class GetProgressArgs(StrictArgsModel):
    student_id: str = Field(
        ...,
        min_length=1,
        description="Target student ID (for example, 'ST012').",
    )
    from_date: Optional[str] = Field(
        default=None,
        alias="from",
        description="Optional inclusive start date in YYYY-MM-DD format.",
    )
    to_date: Optional[str] = Field(
        default=None,
        alias="to",
        description="Optional inclusive end date in YYYY-MM-DD format.",
    )


class SearchFaqsArgs(StrictArgsModel):
    query: str = Field(
        ...,
        min_length=1,
        description="Natural-language question or keywords to match against program FAQs.",
    )


class RescheduleSessionArgs(StrictArgsModel):
    session_id: str = Field(
        ...,
        min_length=1,
        description="ID of the scheduled upcoming session to reschedule (for example, 'S005').",
    )
    new_datetime: str = Field(
        ...,
        min_length=1,
        description="New start datetime in ISO-8601 format (for example, '2026-12-28T17:30:00+05:30').",
    )


class EscalateToCoachArgs(StrictArgsModel):
    student_id: str = Field(
        ...,
        min_length=1,
        description="Target student ID (for example, 'ST009').",
    )
    reason: str = Field(
        ...,
        min_length=1,
        description="Short reason or category for the escalation (for example, 'mentor_change').",
    )
    summary: str = Field(
        ...,
        min_length=1,
        description="Concise description of the issue and context for the student's coach.",
    )


class LogFeedbackArgs(StrictArgsModel):
    student_id: str = Field(
        ...,
        min_length=1,
        description="Target student ID (for example, 'ST010').",
    )
    text: str = Field(
        ...,
        min_length=1,
        description="Feedback or complaint text to record.",
    )
