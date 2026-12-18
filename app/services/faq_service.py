import math
import re
from collections import Counter
from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext, Role

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "any",
        "are",
        "at",
        "be",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "should",
        "the",
        "there",
        "they",
        "this",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "would",
        "you",
        "your",
    }
)

_CANONICAL_TERMS = {
    "sessions": "session",
    "mentoring": "mentor",
    "mentors": "mentor",
    "coaches": "coach",
    "coaching": "coach",
    "parents": "parent",
    "students": "student",
    "workshops": "workshop",
    "payments": "payment",
    "paying": "payment",
    "pay": "payment",
    "refunds": "refund",
    "refunded": "refund",
    "rescheduling": "reschedule",
    "rescheduled": "reschedule",
    "discounts": "discount",
    "hours": "hour",
    "hrs": "hour",
    "minutes": "minute",
    "mins": "minute",
    "min": "minute",
    "holidays": "break",
    "holiday": "break",
    "vacation": "break",
    "escalations": "escalation",
    "escalate": "escalation",
    "applications": "application",
    "apply": "application",
    "universities": "university",
    "college": "university",
    "colleges": "university",
    "pausing": "pause",
    "paused": "pause",
    "reports": "report",
    "days": "day",
    "months": "month",
    "weeks": "week",
    "times": "time",
    "instalments": "instalment",
    "installment": "instalment",
    "installments": "instalment",
    "program": "programme",
    "programs": "programme",
    "programmes": "programme",
    "goals": "goal",
    "milestones": "milestone",
    "roadmaps": "roadmap",
    "misses": "miss",
    "missed": "miss",
    "missing": "miss",
    "protects": "protect",
    "protected": "protect",
    "protection": "protect",
    "privacy": "protect",
    "private": "protect",
    "activities": "activity",
    "reach": "contact",
    "switch": "change",
    "switching": "change",
    "changing": "change",
    "swap": "change",
}


def _tokenize(text: str) -> list[str]:
    tokens = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if raw in _STOPWORDS:
            continue
        canonical = _CANONICAL_TERMS.get(raw, raw)
        if canonical not in _STOPWORDS:
            tokens.append(canonical)
    return tokens


def _visible_latest_faqs(caller: CallerContext, repo: JsonRepository) -> list[dict[str, Any]]:
    raw_faqs = repo.read_faqs()
    if caller.role == Role.COACH:
        visible = list(raw_faqs)
    else:
        visible = [faq for faq in raw_faqs if faq.get("audience") == "all"]

    # Keep the newest entry when multiple FAQs share the exact same question.
    latest_by_question: dict[str, dict[str, Any]] = {}
    for faq in visible:
        key = " ".join(faq["question"].lower().split())
        existing = latest_by_question.get(key)
        if existing is None or faq["updated_at"] > existing["updated_at"]:
            latest_by_question[key] = faq

    return list(latest_by_question.values())


def search_faqs(
    caller: CallerContext, query: str, repo: JsonRepository
) -> dict[str, Any]:
    """Deterministically match a query against audience-visible, up-to-date FAQs."""
    if not isinstance(query, str) or not query.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "query must be a non-empty string."
        )

    query_tokens = _tokenize(query)
    if not query_tokens:
        return {"results": []}

    unique_query_tokens = list(dict.fromkeys(query_tokens))
    faqs = _visible_latest_faqs(caller, repo)
    if not faqs:
        return {"results": []}

    doc_freq: Counter[str] = Counter()
    faq_token_data: list[tuple[dict[str, Any], set[str], set[str]]] = []
    for faq in faqs:
        q_tokens = set(_tokenize(faq["question"]))
        a_tokens = set(_tokenize(faq["answer"]))
        faq_token_data.append((faq, q_tokens, a_tokens))
        for tok in q_tokens | a_tokens:
            doc_freq[tok] += 1

    total_docs = len(faqs)
    unknown_idf = math.log((total_docs + 1) / 1.0) + 1.0
    idf_map = {
        tok: math.log((total_docs + 1) / (df + 1.0)) + 1.0
        for tok, df in doc_freq.items()
    }
    total_query_idf = sum(idf_map.get(tok, unknown_idf) for tok in unique_query_tokens)

    normalized_query = " ".join(query.lower().split())
    scored: list[tuple[float, str, dict[str, Any]]] = []

    for faq, q_tokens, a_tokens in faq_token_data:
        matched_q = [tok for tok in unique_query_tokens if tok in q_tokens]
        matched_a = [tok for tok in unique_query_tokens if tok in a_tokens]
        matched_any = [tok for tok in unique_query_tokens if tok in q_tokens or tok in a_tokens]

        if not matched_any:
            continue

        matched_any_idf = sum(idf_map.get(tok, unknown_idf) for tok in matched_any)
        coverage = matched_any_idf / total_query_idf if total_query_idf > 0 else 0.0

        # Reject weak accidental single-word overlaps on multi-word unrelated queries.
        if len(unique_query_tokens) >= 2 and coverage < 0.38 and len(matched_any) < 2:
            continue

        q_idf = sum(idf_map.get(tok, unknown_idf) for tok in matched_q)
        a_idf = sum(idf_map.get(tok, unknown_idf) for tok in matched_a)
        phrase_bonus = 5.0 if normalized_query in " ".join(faq["question"].lower().split()) else 0.0
        score = (3.0 * q_idf) + (1.0 * a_idf) + phrase_bonus
        scored.append((score, faq["updated_at"], faq))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    results = [
        {
            "faq_id": faq["faq_id"],
            "question": faq["question"],
            "answer": faq["answer"],
            "updated_at": faq["updated_at"],
        }
        for _, _, faq in scored[:5]
    ]
    return {"results": results}
