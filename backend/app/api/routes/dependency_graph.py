
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.repository_ingestion import RepositoryIngestion
from app.models.repository import Repository
from app.schemas.dependency_graph import (
    DependencyGraphResponse,
    DependencyGraphNeighborsResponse,
    DependencyGraphDeclarationResponse,
)
from app.services.dependency_graph import (
    DEFAULT_NODE_TYPES,
    DEFAULT_RELATIONSHIP_TYPES,
    get_dependency_graph,
     get_dependency_graph_declarations
)


from app.services.dependency_graph_neighbors import (
    get_dependency_graph_neighbors,
)
from app.services.repository_service import get_repository

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Dependency Graph"])

@router.get(
    "/repositories/{repository_id}/ingestions/{ingestion_id}/graph",
    response_model=DependencyGraphResponse,
)
async def get_repository_dependency_graph(
    repository_id: int,
    ingestion_id: int,
    node_types: list[str] = Query(default=DEFAULT_NODE_TYPES),
    relationship_types: list[str] = Query(
        default=DEFAULT_RELATIONSHIP_TYPES
    ),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db),
):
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
        return await get_dependency_graph(
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            node_types=node_types,
            relationship_types=relationship_types,
            offset=offset,
            limit=limit,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception:
        logger.exception(
            "Dependency graph retrieval failed: "
            "repository_id=%s ingestion_id=%s",
            repository_id,
            ingestion_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Dependency graph retrieval failed. Check backend logs.",
        )


@router.get(
    "/repositories/{repository_id}/ingestions/{ingestion_id}/graph/{node_id}/neighbors",
    response_model=DependencyGraphNeighborsResponse,
)
async def get_graph_neighbors(
    repository_id: int,
    ingestion_id: int,
    node_id: str,
    node_types: list[str] | None = Query(default=None),
    relationship_types: list[str] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    # Keep the same PostgreSQL validation used by the existing graph route.
    repository = await db.get(Repository, repository_id)

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )

    ingestion = await db.get(RepositoryIngestion, ingestion_id)

    if ingestion is None or ingestion.repository_id != repository_id:
        raise HTTPException(
            status_code=404,
            detail="Ingestion not found for this repository",
        )

    try:
        result = await get_dependency_graph_neighbors(
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            node_id=node_id,
            node_types=node_types,
            relationship_types=relationship_types,
            limit=limit,
        )

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Graph node not found",
            )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Dependency graph neighborhood retrieval failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve graph neighbors",
        ) from exc

@router.get(
    "/repositories/{repository_id}/ingestions/{ingestion_id}/graph/declarations",
    response_model=DependencyGraphDeclarationResponse,
)
async def get_repository_graph_declarations(
    repository_id: int,
    ingestion_id: int,
    file_path: str = Query(min_length=1),
    symbol_name: str = Query(min_length=1),
    db: AsyncSession = Depends(get_db),
):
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
        result = await get_dependency_graph_declarations(
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            file_path=file_path,
            symbol_name=symbol_name,
        )

        if not result["declarations"]:
            raise HTTPException(
                status_code=404,
                detail="Declaration not found in the specified file",
            )

        return result

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Graph declaration lookup failed: "
            "repository_id=%s ingestion_id=%s file_path=%s symbol_name=%s",
            repository_id,
            ingestion_id,
            file_path,
            symbol_name,
        )

        raise HTTPException(
            status_code=500,
            detail="Declaration lookup failed. Check backend logs.",
        ) from exc