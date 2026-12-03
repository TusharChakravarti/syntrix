from fastapi import APIRouter,HTTPException,Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.repository import (RepositoryResponse,RepositoryImportRequest)
from app.services.repository_service import (
    get_repository,
    get_organization_repositories,
     save_repository
)
from app.services.github_service import(
   get_installation_repositories,
    )
from app.services.github_installations_service import get_github_installation_by_organization


router = APIRouter(tags = ["repository"])

@router.get(
    "/organizations/{organization_id}/repositories",
    response_model=list[RepositoryResponse]

)
async def get_organization_repositories_route(
    organization_id:int,
   db:AsyncSession = Depends(get_db)
    
):
    repositories = await get_organization_repositories(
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

            return saved_repositories
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail = str(error)
            )
