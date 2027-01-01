
from typing import Any, Literal, TypedDict


class InvestigationState(TypedDict, total=False):
    repository_id: int
    ingestion_id: int
    query: str

    top_k: int
    candidate_k: int
    min_similarity: float

    hybrid_response: dict[str, Any]
    hybrid_results: list[dict[str, Any]]

    graph_response: dict[str, Any]
    graph_enriched_results: list[dict[str, Any]]

    evidence: list[dict[str, Any]]

    structured_report: dict[str, Any]
    report: dict[str, Any]

    cited_evidence_ids: list[str]
    invalid_citation_ids: list[str]
    citation_validation_passed: bool

    claim_verifications: list[dict[str, Any]]
    verification_summary: dict[str, Any]

    status: Literal[
        "pending",
        "retrieving",
        "enriching",
        "analyzing",
        "validating",
        "verifying",
        "completed",
        "completed_with_warnings",
        "insufficient_evidence",
        "verification_failed",
        "failed",
    ]

    errors: list[str]
    metadata: dict[str, Any]
