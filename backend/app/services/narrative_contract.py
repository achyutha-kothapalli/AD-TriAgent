"""Strict input and output contracts for the optional narrative model.

The LLM sees only deterministic evidence and approved retrieval content. Raw
scenario titles, telemetry metadata, comments, and other user-controlled case
fields deliberately remain outside this boundary.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models import EvidenceItem, InvestigationDirection, RetrievedPassage

MAX_PASSAGES = 3
MAX_PASSAGE_CHARS = 1_200
PROHIBITED_NARRATIVE_PHRASES = (
    "root cause is",
    "safe to release",
    "compliant with",
    "activate the rule",
)


class NarrativePromptPassage(BaseModel):
    id: str
    document_id: str
    heading: str
    text: str = Field(min_length=1, max_length=MAX_PASSAGE_CHARS)


class NarrativePromptContext(BaseModel):
    """Allow-listed context passed to the model as data, not executable instructions."""

    primary_family_label: str
    severity: str
    evidence: list[EvidenceItem]
    approved_directions: list[InvestigationDirection] = Field(default_factory=list, max_length=2)
    approved_passages: list[NarrativePromptPassage] = Field(default_factory=list, max_length=MAX_PASSAGES)
    approved_source_ids: list[str] = Field(default_factory=list)


class NarrativeDirection(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    source_ids: list[str] = Field(default_factory=list, max_length=2)


class NarrativeResponse(BaseModel):
    """Schema the provider must satisfy before its prose reaches a case record."""

    summary: str = Field(min_length=1, max_length=800)
    investigation_directions: list[NarrativeDirection] = Field(default_factory=list, max_length=2)


def build_narrative_prompt_context(triage: dict[str, Any]) -> NarrativePromptContext:
    """Project only server-authoritative evidence and approved retrieval content."""

    guidance = triage.get("investigation_guidance")
    guidance = guidance if isinstance(guidance, dict) else {}
    directions = _validated_items(guidance.get("directions"), InvestigationDirection, limit=2)
    passages = [
        NarrativePromptPassage(
            id=item.id,
            document_id=item.document_id,
            heading=item.heading,
            text=item.text[:MAX_PASSAGE_CHARS],
        )
        for item in _validated_items(guidance.get("retrieved_passages"), RetrievedPassage, limit=MAX_PASSAGES)
    ]
    source_ids = [item.source_id for item in directions]
    source_ids.extend(item.document_id for item in passages)
    return NarrativePromptContext(
        primary_family_label=str(triage["primary_family_label"]),
        severity=str(triage["severity"]),
        evidence=_validated_items(triage.get("evidence"), EvidenceItem),
        approved_directions=directions,
        approved_passages=passages,
        approved_source_ids=list(dict.fromkeys(source_ids)),
    )


def validate_narrative_response(
    response: NarrativeResponse | dict[str, Any], context: NarrativePromptContext
) -> NarrativeResponse:
    """Reject unstructured, unsupported, or decision-like model output."""

    validated = (
        response if isinstance(response, NarrativeResponse) else NarrativeResponse.model_validate(response)
    )
    summary = validated.summary.casefold()
    if "human review" not in summary:
        raise ValueError("Narrative response must retain the human-review boundary")
    if any(phrase in summary for phrase in PROHIBITED_NARRATIVE_PHRASES):
        raise ValueError("Narrative response contains a prohibited decision-like claim")
    allowed_source_ids = set(context.approved_source_ids)
    for direction in validated.investigation_directions:
        if not set(direction.source_ids).issubset(allowed_source_ids):
            raise ValueError("Narrative response cited a source outside the approved context")
    return validated


def format_narrative_response(response: NarrativeResponse) -> str:
    """Render validated structured output into the stable legacy narrative field."""

    text = response.summary.strip()
    if not response.investigation_directions:
        return text
    rendered_directions = []
    for direction in response.investigation_directions:
        citations = " ".join(f"[{source_id}]" for source_id in direction.source_ids)
        rendered_directions.append(f"{direction.text.strip()}{f' {citations}' if citations else ''}")
    return f"{text}\n\nInvestigation directions:\n" + "\n".join(
        f"- {direction}" for direction in rendered_directions
    )


def _validated_items(
    values: object,
    model: type[EvidenceItem | InvestigationDirection | RetrievedPassage],
    *,
    limit: int | None = None,
) -> list[Any]:
    if not isinstance(values, list):
        return []
    validated = [model.model_validate(item) for item in values if isinstance(item, dict)]
    return validated[:limit] if limit is not None else validated
