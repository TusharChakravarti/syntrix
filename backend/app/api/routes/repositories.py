from fastapi import APIRouter,HTTPException,Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.repository import RepositoryResponse
from app.services.repository_service import (
    get_repository,
    get_organization_repositories
)
from app.services.github_service import(
    get_github_installations,
    get_installation_repositories
)
from app.services.repository_service import save_repository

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

    return repository