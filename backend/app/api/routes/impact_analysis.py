
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.repository_ingestion import RepositoryIngestion
from app.services.repository_service import get_repository
from app.services.impact_analysis import analyze_function_impact
from app.schemas.impact_analysis import ImpactAnalysisResponse


import logging

logger = logging.getLogger(__name__)




router = APIRouter(tags=["Impact Analysis"])


@router.get(
    "/repositories/{repository_id}/ingestions/{ingestion_id}/impact/{graph_id}",
    response_model=ImpactAnalysisResponse,
)
async def get_function_impact(
    repository_id: int,
    ingestion_id: int,
    graph_id: str,
    db: AsyncSession = Depends(get_db),
):
    logger.info("IMPACT API INPUT")
    logger.info("repository_id: %r", repository_id)
    logger.info("ingestion_id: %r", ingestion_id)
    logger.info("graph_id: %r", graph_id)
    logger.info("graph_id length: %s", len(graph_id))
    
    repository = await get_repository(db, repository_id)

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )

    ingestion_result = await db.execute(
        select(RepositoryIngestion).where(
            RepositoryIngestion.id == ingestion_id,
            RepositoryIngestion.repository_id == repository_id,
        )
    )

    ingestion = ingestion_result.scalar_one_or_none()

    if ingestion is None:
        raise HTTPException(
            status_code=404,
            detail="Ingestion not found for this repository",
        )

    try:
        impact = await analyze_function_impact(
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            graph_id=graph_id,
        )

    except Exception:
        logger.exception(
            "Impact analysis failed: repository_id=%s ingestion_id=%s graph_id=%s",
            repository_id,
            ingestion_id,
            graph_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Impact analysis failed. Check backend logs.",
        )

    if impact is None:
        raise HTTPException(
            status_code=404,
            detail="Function not found in this ingestion",
        )

    return impact
