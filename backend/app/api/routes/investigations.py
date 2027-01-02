
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.repository import Repository
from app.models.repository_ingestion import RepositoryIngestion
from app.schemas.investigation import (
    InvestigationRequest,
    InvestigationResponse,
)
from app.services.investigation.graph import investigation_graph


logger = logging.getLogger(__name__)

router = APIRouter(tags=["Code Investigation"])


@router.post(
    "/repositories/{repository_id}/ingestions/{ingestion_id}/investigations",
    response_model=InvestigationResponse,
    status_code=200,
)
async def investigate_repository_code(
    repository_id: int,
    ingestion_id: int,
    request: InvestigationRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Investigate a repository using hybrid retrieval,
    Neo4j graph enrichment, and evidence verification.
    """

    # 1. Validate repository.
    repository = await db.get(Repository, repository_id)

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )

    # 2. Validate ingestion belongs to the requested repository.
    ingestion = await db.get(
        RepositoryIngestion,
        ingestion_id,
    )

    if ingestion is None or ingestion.repository_id != repository_id:
        raise HTTPException(
            status_code=404,
            detail="Ingestion not found for this repository",
        )

    # 3. Prepare initial LangGraph state.
    initial_state: dict[str, Any] = {
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "query": request.query,
        "top_k": request.top_k,
        "candidate_k": request.candidate_k,
        "min_similarity": request.min_similarity,
        "status": "pending",
        "errors": [],
        "metadata": {},
    }

    try:
        # 4. Execute the existing compiled investigation workflow.
        result = await investigation_graph.ainvoke(
            initial_state,
            config={
                "run_name": "syntrix_api_investigation",
                "tags": [
                    "syntrix",
                    "api",
                    "investigation",
                ],
                "metadata": {
                    "repository_id": repository_id,
                    "ingestion_id": ingestion_id,
                },
            },
        )

        # 5. Convert the final LangGraph state into the API response.
        return InvestigationResponse(
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            query=request.query,
            status=result.get("status", "failed"),
            report=result.get("structured_report"),
            evidence=result.get("evidence", []),
            citation_validation_passed=result.get(
                "citation_validation_passed"
            ),
            cited_evidence_ids=result.get(
                "cited_evidence_ids", []
            ),
            invalid_citation_ids=result.get(
                "invalid_citation_ids", []
            ),
            claim_verifications=result.get(
                "claim_verifications", []
            ),
            verification_summary=result.get(
                "verification_summary", {}
            ),
            metadata=result.get("metadata", {}),
            errors=result.get("errors", []),
        )

    except Exception as exc:
        logger.exception(
            "Code investigation failed: "
            "repository_id=%s ingestion_id=%s",
            repository_id,
            ingestion_id,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Code investigation failed. "
                "Check backend logs for details."
            ),
        ) from exc
