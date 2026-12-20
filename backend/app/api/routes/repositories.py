import logging
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.repository_ingestion import RepositoryIngestion
from app.api.deps import get_db

from app.models.repository_ingestion import RepositoryIngestion
from app.services.graph_ingestion import sync_ingestion_to_neo4j

from app.schemas.repository import (
    RepositoryResponse,
    RepositoryImportRequest,
    RepositoryIngestionRequest,
    RepositoryIngestionResponse,
)

from app.services.repository_service import (
    get_repository,
    get_organization_repositories as fetch_organization_repositories,
    save_repository,
)

from app.services.github_service import get_installation_repositories

from app.services.github_installations_service import (
    get_github_installation_by_organization,
)

from app.services.repository_ingestion_service import ingest_repository


logger = logging.getLogger(__name__)

router = APIRouter(tags = ["repository"])

@router.get(
    "/organizations/{organization_id}/repositories",
    response_model=list[RepositoryResponse]

)
async def get_organization_repositories_route(
    organization_id:int,
   db:AsyncSession = Depends(get_db)
    
):
    repositories = await fetch_organization_repositories(
        db,
        organization_id
    )
    return repositories

@router.get(
    "/repositories/{repository_id}",
    response_model=RepositoryResponse

    
)
async def get_repository_route(
    repository_id:int,
    db:AsyncSession = Depends(get_db)
):
    repository = await get_repository(
        db,
        repository_id
    )
    if not repository:
        raise HTTPException(
            status_code=404,
             detail="Repository not found"
        )

    return repository

@router.post("/organizations/{organization_id}/repositories/import",
             response_model=list[RepositoryResponse]
             )
async def import_repository_route(
    organization_id:int,
    request:RepositoryImportRequest,
    db:AsyncSession = Depends(get_db)
):
    installation = await get_github_installation_by_organization(
        db,
        organization_id
    )

    if not installation:
        raise HTTPException(
            status_code=404,
            detail="GitHub installation not connected to this organization"
        )

    installation_id = installation.installation_id

    github_repositories = await get_installation_repositories(
        installation_id
    )

    if len(request.github_repo_ids) != len(set(request.github_repo_ids)):
        raise HTTPException(
            status_code=400,
            detail = "Duplicate repository IDs are not allowed"
        )

    selected_repositories = [repo for repo in github_repositories if repo["id"] in request.github_repo_ids ]

    if len(selected_repositories) != len(request.github_repo_ids):
        raise HTTPException(
            status_code=400,
            detail ="One or more selected repositories are not accessible "
        )

    saved_repositories = []

    for github_repo in selected_repositories:
        try:
            repository = await save_repository(
            db,
            organization_id,
            github_repo
            )

            saved_repositories.append(repository)

   
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail = str(error)
            )

    return saved_repositories


@router.post(
    "/repositories/{repository_id}/ingestions",
    response_model=RepositoryIngestionResponse,
    status_code=201,
)
async def create_repository_ingestion_route(
    repository_id: int,
    request: RepositoryIngestionRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    # Verify that the repository exists.
    repository = await get_repository(db, repository_id)

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )

    # Verify that its organization has a GitHub installation.
    installation = await get_github_installation_by_organization(
        db,
        repository.organization_id,
    )

    if installation is None:
        raise HTTPException(
            status_code=409,
            detail="GitHub installation not connected to this organization",
        )

    # Use the requested branch, or the repository's default branch.
    branch = request.branch if request else None

    try:
        ingestion = await ingest_repository(
            db=db,
            repository_id=repository_id,
            branch=branch,
        )

        return ingestion

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        logger.exception(
            "Repository ingestion failed for repository_id=%s",
            repository_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Repository ingestion failed. Check the ingestion record for details.",
        ) from error


@router.get(
    "/repositories/{repository_id}/ingestions",
    response_model=list[RepositoryIngestionResponse],
)
async def get_repository_ingestions_route(
    repository_id: int,
    db: AsyncSession = Depends(get_db),
):
    repository = await get_repository(db, repository_id)

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )

    result = await db.execute(
        select(RepositoryIngestion)
        .where(RepositoryIngestion.repository_id == repository_id)
        .order_by(RepositoryIngestion.created_at.desc())
    )

    return result.scalars().all()

@router.post(
     "/repositories/{repository_id}/ingestions/{ingestion_id}/graph-sync",
     response_model=dict[str, int]

)
async def sync_repository_ingestion_graph_route(
    repository_id: int,
    ingestion_id: int,
    db: AsyncSession = Depends(get_db),
):
    repository = await get_repository(db,repository_id)
    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found",
        )
    result = await db.execute(
        select(RepositoryIngestion).where(
            RepositoryIngestion.id == ingestion_id,
            RepositoryIngestion.repository_id == repository_id
        )
    )
    ingestion = result.scalar_one_or_none()
    if ingestion is None:
        raise HTTPException(
            status_code=404,
            detail="Ingestion not found for this repository",
        )
    if ingestion.status!="completed":
        raise HTTPException(
            status_code=409,
            detail="Only completed ingestions can be synchronized",
        )

    try:
         return await sync_ingestion_to_neo4j(db, ingestion_id)
    except Exception as error:
        logger.exception(
            "Graph synchronization failed for repository %s, ingestion %s",
            repository_id,
            ingestion_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Graph synchronization failed",
        ) from error





