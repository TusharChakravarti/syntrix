
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.core.database import AsyncSessionLocal
from app.schemas.investigation import InvestigationReport
from app.schemas.retrieval import HybridSearchResponse
from app.services.retrieval.graph_enrichment import (
    enrich_hybrid_results_with_graph,
)
from app.services.retrieval.hybrid_search import hybrid_search
from app.services.investigation.prompts import INVESTIGATION_PROMPT


from app.schemas.evidence_verification import (
    ClaimVerification,
    EvidenceVerificationReport,
)
from app.services.investigation.prompts import (
    EVIDENCE_VERIFICATION_PROMPT,
)
from app.services.llm.factory import (
    create_reasoning_llm,
    create_routine_llm,
)

async def retrieve_code_context(
    state: dict[str, Any],
) -> dict[str, Any]:

    async with AsyncSessionLocal() as db:
        response = await hybrid_search(
            db=db,
            repository_id=state["repository_id"],
            ingestion_id=state["ingestion_id"],
            query=state["query"],
            top_k=state.get("top_k", 10),
            candidate_k=state.get("candidate_k", 20),
            min_similarity=state.get("min_similarity", 0.0),
        )

    return {
        "hybrid_response": response.model_dump(mode="json"),
        "hybrid_results": [
            result.model_dump(mode="json")
            for result in response.results
        ],
        "status": "enriching",
        "metadata": {
            **state.get("metadata", {}),
            "semantic_results_count": response.semantic_results_count,
            "keyword_results_count": response.keyword_results_count,
            "fused_results_count": response.fused_results_count,
        },
    }


async def enrich_code_context_with_graph(
    state: dict[str, Any],
) -> dict[str, Any]:

    hybrid_response = HybridSearchResponse.model_validate(
        state["hybrid_response"]
    )

    async with AsyncSessionLocal() as db:
        response = await enrich_hybrid_results_with_graph(
            db=db,
            hybrid_response=hybrid_response,
            max_relationships_per_symbol=25,
        )

    return {
        "graph_response": response.model_dump(mode="json"),
        "graph_enriched_results": [
            result.model_dump(mode="json")
            for result in response.results
        ],
        "status": "analyzing",
        "metadata": {
            **state.get("metadata", {}),
            "graph_enriched_chunks": response.graph_enriched_chunks,
            "graph_nodes_found": response.graph_nodes_found,
            "graph_relationships_found": (
                response.graph_relationships_found
            ),
        },
    }


def prepare_evidence(
    results: list[dict[str, Any]],
) -> list[dict[str, Any]]:

    evidence = []

    for index, result in enumerate(results, start=1):
        evidence_id = f"E{index}"

        graph_context = result.get("graph_context") or {}

        relationships = []

        for relationship in graph_context.get(
            "relationships", []
        ):
            neighbor = relationship.get("neighbor") or {}

            relationships.append(
                {
                    "direction": relationship.get("direction"),
                    "relationship": relationship.get(
                        "relationship_type"
                    ),
                    "node_type": neighbor.get("node_type"),
                    "qualified_name": (
                        neighbor.get("qualified_name")
                        or neighbor.get("name")
                        or neighbor.get("file_path")
                    ),
                    "file_path": neighbor.get("file_path"),
                    "start_line": neighbor.get("start_line"),
                    "end_line": neighbor.get("end_line"),
                }
            )

        evidence.append(
            {
                "evidence_id": evidence_id,
                "chunk_id": result.get("chunk_id"),
                "file_path": result.get("file_path"),
                "language": result.get("language"),
                "symbol_name": (
                    result.get("qualified_name")
                    or result.get("symbol_name")
                ),
                "symbol_type": result.get("symbol_type"),
                "start_line": result.get("start_line"),
                "end_line": result.get("end_line"),
                "content": (result.get("content") or "")[:3000],
                "relationships": relationships,
            }
        )

    return evidence


async def investigate_code(
    state: dict[str, Any],
    config: RunnableConfig | None = None,
) -> dict[str, Any]:

    results = state.get("graph_enriched_results", [])

    if not results:
        return {
            "status": "insufficient_evidence",
            "errors": [
                *state.get("errors", []),
                "No code evidence was available for investigation.",
            ],
        }

    evidence = prepare_evidence(results)

    evidence_json = json.dumps(
        evidence,
        indent=2,
        ensure_ascii=False,
    )

    llm = create_reasoning_llm()

    # Ask LangChain to parse the model response into our Pydantic schema.
    structured_llm = llm.with_structured_output(
        InvestigationReport
    )

    investigation_chain = INVESTIGATION_PROMPT | structured_llm

    runnable_config: RunnableConfig = {
        "run_name": "syntrix_code_investigation",
        "tags": [
            "syntrix",
            "investigation",
            "gemini-reasoning",
        ],
        "metadata": {
            "repository_id": state["repository_id"],
            "ingestion_id": state["ingestion_id"],
        },
    }

    if config:
        runnable_config["callbacks"] = config.get("callbacks", [])

    report = await investigation_chain.ainvoke(
        {
            "query": state["query"],
            "evidence_json": evidence_json,
        },
        config=runnable_config,
    )

    if not isinstance(report, InvestigationReport):
        report = InvestigationReport.model_validate(report)

    structured_report = report.model_dump(mode="json")

    return {
        "evidence": evidence,
        "structured_report": structured_report,
        "report": structured_report,
        "status": "validating",
        "metadata": {
            **state.get("metadata", {}),
            "evidence_count": len(evidence),
            "reasoning_model": "Gemini reasoning model",
        },
    }


def collect_claims(
    report: InvestigationReport,
) -> list[Any]:

    return [
        report.summary,
        *report.relevant_locations,
        *report.dependency_analysis,
        *report.findings,
        report.conclusion,
    ]


async def validate_investigation_evidence(
    state: dict[str, Any],
) -> dict[str, Any]:

    raw_report = state.get("structured_report")

    if not raw_report:
        return {
            "status": "failed",
            "citation_validation_passed": False,
            "errors": [
                *state.get("errors", []),
                "Structured investigation report is missing.",
            ],
        }

    report = InvestigationReport.model_validate(raw_report)

    valid_evidence_ids = {
        item["evidence_id"]
        for item in state.get("evidence", [])
    }

    claims = collect_claims(report)

    cited_evidence_ids = list(
        dict.fromkeys(
            evidence_id
            for claim in claims
            for evidence_id in claim.evidence_ids
        )
    )

    invalid_citation_ids = [
        evidence_id
        for evidence_id in cited_evidence_ids
        if evidence_id not in valid_evidence_ids
    ]

    # Every claim must have at least one valid evidence reference.
    claims_without_valid_evidence = [
        claim.claim
        for claim in claims
        if not any(
            evidence_id in valid_evidence_ids
            for evidence_id in claim.evidence_ids
        )
    ]

    validation_passed = (
        bool(claims)
        and not invalid_citation_ids
        and not claims_without_valid_evidence
    )

    errors = list(state.get("errors", []))

    if invalid_citation_ids:
        errors.append(
            "Invalid evidence IDs: "
            + ", ".join(invalid_citation_ids)
        )

    if claims_without_valid_evidence:
        errors.append(
            "One or more claims have no valid evidence references."
        )

    return {
        "status": (
           "verifying" if validation_passed else "failed"
        ),
        "citation_validation_passed": validation_passed,
        "cited_evidence_ids": cited_evidence_ids,
        "invalid_citation_ids": invalid_citation_ids,
        "errors": errors,
        "metadata": {
            **state.get("metadata", {}),
            "cited_evidence_count": len(cited_evidence_ids),
            "invalid_citation_count": len(invalid_citation_ids),
            "citation_validation_passed": validation_passed,
        },
    }


async def mark_insufficient_evidence(
    state: dict[str, Any],
) -> dict[str, Any]:

    return {
        "status": "insufficient_evidence",
        "errors": [
            *state.get("errors", []),
            "Insufficient code evidence to investigate this question.",
        ],
        "metadata": {
            **state.get("metadata", {}),
            "insufficient_evidence": True,
        },
    }


def extract_report_claims(
    report: dict[str, Any],
) -> list[dict[str, Any]]:
    """Convert the structured report into individually verifiable claims."""

    claims = []

    sections = [
        ("summary", "summary"),
        ("relevant_locations", "relevant_locations"),
        ("dependency_analysis", "dependency_analysis"),
        ("findings", "findings"),
        ("conclusion", "conclusion"),
    ]

    for section, value in sections:
        if section in ("summary", "conclusion"):
            claim = report.get(section)

            if claim:
                claims.append(
                    {
                        "claim_id": section,
                        **claim,
                    }
                )

            continue

        for index, claim in enumerate(report.get(section, [])):
            claims.append(
                {
                    "claim_id": f"{section}.{index}",
                    **claim,
                }
            )

    return claims


def build_verification_payload(
    claims: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach only the cited evidence to each claim."""

    evidence_map = {
        item["evidence_id"]: item
        for item in evidence
    }

    payload = []

    for claim in claims:
        cited_evidence = [
            evidence_map[evidence_id]
            for evidence_id in claim["evidence_ids"]
            if evidence_id in evidence_map
        ]

        payload.append(
            {
                "claim_id": claim["claim_id"],
                "claim": claim["claim"],
                "cited_evidence": cited_evidence,
            }
        )

    return payload


async def verify_investigation_claims(
    state: dict[str, Any],
) -> dict[str, Any]:
    """Verify whether the source evidence supports each report claim."""

    report = state.get("structured_report")
    evidence = state.get("evidence", [])

    if not report or not evidence:
        return {
            "status": "verification_failed",
            "errors": [
                *state.get("errors", []),
                "Missing report or evidence for claim verification.",
            ],
        }

    claims = extract_report_claims(report)

    if not claims:
        return {
            "status": "verification_failed",
            "errors": [
                *state.get("errors", []),
                "No claims available for verification.",
            ],
        }

    verification_payload = build_verification_payload(
        claims=claims,
        evidence=evidence,
    )

    # Routine model: Gemini 3.5 Flash-Lite.
    llm = create_routine_llm()

    structured_llm = llm.with_structured_output(
        EvidenceVerificationReport
    )

    verification_chain = (
        EVIDENCE_VERIFICATION_PROMPT | structured_llm
    )

    result = await verification_chain.ainvoke(
        {
            "claims_json": json.dumps(
                verification_payload,
                indent=2,
                ensure_ascii=False,
            )
        },
        config={
            "run_name": "syntrix_evidence_verification",
            "tags": [
                "syntrix",
                "evidence-verification",
            ],
            "metadata": {
                "repository_id": state["repository_id"],
                "ingestion_id": state["ingestion_id"],
            },
        },
    )

    if not isinstance(result, EvidenceVerificationReport):
        result = EvidenceVerificationReport.model_validate(result)

    expected_ids = {
        claim["claim_id"]
        for claim in claims
    }

    actual_ids = [
        item.claim_id
        for item in result.verifications
    ]

    # Fail closed if the verifier omits or duplicates any claim.
    if (
        len(actual_ids) != len(set(actual_ids))
        or set(actual_ids) != expected_ids
    ):
        return {
            "status": "verification_failed",
            "errors": [
                *state.get("errors", []),
                "Verifier returned missing or duplicate claim IDs.",
            ],
        }

    evidence_ids = {
        item["evidence_id"]
        for item in evidence
    }

    cited_ids_by_claim = {
        claim["claim_id"]: set(claim["evidence_ids"])
        for claim in claims
    }

    for verification in result.verifications:
        allowed_ids = cited_ids_by_claim[verification.claim_id]

        # A verifier cannot introduce evidence not cited by the claim.
        if not set(
            verification.supporting_evidence_ids
        ).issubset(allowed_ids & evidence_ids):
            return {
                "status": "verification_failed",
                "errors": [
                    *state.get("errors", []),
                    (
                        "Verifier returned evidence outside the "
                        f"claim's citations: {verification.claim_id}"
                    ),
                ],
            }

        if (
            verification.status == "supported"
            and not verification.supporting_evidence_ids
        ):
            return {
                "status": "verification_failed",
                "errors": [
                    *state.get("errors", []),
                    (
                        "Verifier marked a claim supported without "
                        f"supporting evidence: {verification.claim_id}"
                    ),
                ],
            }

        if (
            verification.status == "unsupported"
            and verification.supporting_evidence_ids
        ):
            return {
                "status": "verification_failed",
                "errors": [
                    *state.get("errors", []),
                    (
                        "Verifier marked a claim unsupported but "
                        "provided supporting evidence: "
                        f"{verification.claim_id}"
                    ),
                ],
            }

    counts = {
        "supported": 0,
        "partially_supported": 0,
        "unsupported": 0,
    }

    for item in result.verifications:
        counts[item.status] += 1

    has_warnings = (
        counts["partially_supported"] > 0
        or counts["unsupported"] > 0
    )
    claims_by_id = {
    claim["claim_id"]: claim["claim"]
    for claim in claims
}

    claim_verifications = [
        {
            "claim_id": item.claim_id,
            "claim": claims_by_id[item.claim_id],
            "status": item.status,
            "explanation": item.explanation,
            "supporting_evidence_ids": item.supporting_evidence_ids,
        }
        for item in result.verifications
    ]

    return {
        "claim_verifications": claim_verifications,
        "verification_summary": {
            **counts,
            "total_claims": len(result.verifications),
            "all_supported": not has_warnings,
        },
        "status": (
            "completed_with_warnings"
            if has_warnings
            else "completed"
        ),
        "metadata": {
            **state.get("metadata", {}),
            "verification_model": "Gemini routine model",
            "verification_counts": counts,
            "verification_total_claims": len(
                result.verifications
            ),
        },
    }
