from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .llm import extract_with_llm
from .rules import (
    _apply_interpretation_gates,
    _item,
    _validate_quotes,
    analyse_request,
    apply_client_reply,
    collect_questions,
    score_items,
)
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    EvidenceItem,
    Polarity,
    ProjectType,
    ReplyRequest,
    ReplyResponse,
    ReviewFlag,
    Status,
)

logger = logging.getLogger("briefready")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("BriefReady API started; request content is not persisted.")
    yield
    logger.info("BriefReady API stopped.")


app = FastAPI(
    title="BriefReady API",
    version="1.0.0",
    description="Evidence-gated project brief extraction and review.",
    lifespan=lifespan,
)

allowed_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "BriefReady API",
        "llm_configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "storage": "none",
    }


def _append_ai_items(text: str, items: list[EvidenceItem], proposals: list[dict[str, Any]]) -> list[EvidenceItem]:
    """Use AI only as a proposer. Gate 1 and Gate 2 run again on every proposal."""
    result = list(items)
    next_index = len(result) + 1
    for proposal in proposals:
        quote = str(proposal.get("quote", "")).strip()
        label = str(proposal.get("label", "")).strip()
        category = str(proposal.get("category", "")).strip().lower()
        if not quote or not label or not quote_is_exact(text, quote):
            continue
        if any(existing.quote and re.sub(r"\s+", " ", existing.quote).casefold() == re.sub(r"\s+", " ", quote).casefold() for existing in result):
            continue
        start = text.find(quote)
        if start < 0:
            continue
        kind = category if category in {"deliverable", "feature", "number", "decision"} else "decision"
        key = proposal.get("key") or re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_")
        polarity = Polarity.excluded if str(proposal.get("polarity", "required")).lower() == "excluded" else Polarity.required
        item = _item(
            index=next_index,
            key=str(key),
            label=label,
            kind=kind,
            quote=quote,
            start=start,
            end=start + len(quote),
            polarity=polarity,
            status=Status.unclear,
            reason="AI proposal; exact quote verified by Gate 1. A reviewer must confirm the interpretation.",
        )
        item.flags.append(
            ReviewFlag(
                type="ai_review",
                message="This item was proposed by the AI and is not covered by a matching deterministic rule. Review its meaning before confirming it.",
            )
        )
        condition = proposal.get("condition")
        if condition:
            item.condition = str(condition)
            item.status = Status.unclear
            item.flags.append(ReviewFlag(type="condition", message=f"AI detected a condition: {condition}. Human review is required."))
        result.append(item)
        next_index += 1

    _apply_interpretation_gates(text, result)
    result, _, _ = _validate_quotes(text, result)

    # Rechecking the original rule items is intentional (conflicts can span AI
    # proposals), but it can rediscover the same flag/question. Keep one of each.
    for item in result:
        unique_flags = {}
        for flag in item.flags:
            unique_flags[(flag.type, flag.message)] = flag
        item.flags = list(unique_flags.values())

        unique_questions = {}
        for question in item.questions:
            unique_questions[question.key] = question
        item.questions = list(unique_questions.values())

    result.sort(key=lambda item: (item.kind == "missing", item.start if item.start is not None else 10**9, item.id))
    for index, item in enumerate(result, start=1):
        previous_id = item.id
        item.id = f"item-{index:03d}"
        for question in item.questions:
            if question.key.endswith(previous_id) and question.key.startswith(("negation-", "condition-", "tension-")):
                question.key = question.key.split("-", 1)[0] + f"-{item.id}"
    return result


def quote_is_exact(text: str, quote: str) -> bool:
    collapse = lambda value: re.sub(r"\s+", " ", value).strip()
    return bool(collapse(quote)) and collapse(quote) in collapse(text)


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    text = request.text.strip()
    project_type, items, quote_gate = analyse_request(text, request.project_type)
    ai_used = False
    engine = "rules"
    notice = "Rules-only mode is active. Add an LLM API key to enable optional extraction; all confirmation gates stay server-side."

    proposals = await extract_with_llm(text)
    if proposals is not None:
        items = _append_ai_items(text, items, proposals)
        ai_used = True
        engine = "rules + AI"
        notice = "AI proposals were checked by the same quote and interpretation gates. Review flags still require a person."
        quoted = [item for item in items if item.quote]
        verified = sum(quote_is_exact(text, item.quote or "") for item in quoted)
        quote_gate = f"{verified}/{len(quoted)} quotes verified"

    return AnalyzeResponse(
        original_text=text,
        project_type=project_type,
        items=items,
        questions=collect_questions(items),
        score=score_items(items),
        quote_gate=quote_gate,
        engine=engine,
        ai_used=ai_used,
        notice=notice,
    )


@app.post("/api/reply", response_model=ReplyResponse)
def reply(request: ReplyRequest) -> ReplyResponse:
    try:
        items, before_score, after_score, changes, matched_count, message = apply_client_reply(
            request.original_text,
            request.project_type,
            request.items,
            request.reply_text,
        )
    except Exception as exc:  # Defensive boundary for user-edited item payloads.
        logger.exception("Could not apply client reply")
        raise HTTPException(status_code=422, detail="Could not apply the client reply to the current review.") from exc

    return ReplyResponse(
        items=items,
        questions=collect_questions(items),
        before_score=before_score,
        after_score=after_score,
        changes=changes,
        matched_count=matched_count,
        message=message,
    )
