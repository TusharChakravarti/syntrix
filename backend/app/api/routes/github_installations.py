from fastapi import APIRouter,HTTPException,Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from app.models.organization import Organization
from app.api.deps import get_db
from app.schemas.github_installation import GitHubInstallationResponse
from app.services.github_service import get_github_installations

from app.services.github_service import get_installation_repositories

from app.services.github_installations_service import (
    get_github_installation_by_organization,
    save_github_installation
)
router = APIRouter(prefix="/organizations",tags = ["github-installation"])

@router.post(
    "/{organization_id}/github_installations",
    response_model=GitHubInstallationResponse,
)
async def connect_github_installation_route(
    organization_id: int,
    db: AsyncSession = Depends(get_db),
):
    organization = await db.get(Organization, organization_id)

    if not organization:
        raise HTTPException(
            status_code=404,
            detail="Organization not found",
        )

    # Return the existing installation if already connected.
    existing_installation = await get_github_installation_by_organization(
        db, organization_id
    )

    if existing_installation:
        return existing_installation

    installations = await get_github_installations()

    if not installations:
        raise HTTPException(
            status_code=404,
            detail="No Github App installation found",
        )

    installation = installations[0]

    try:
        github_installation = await save_github_installation(
            db, organization_id, installation
        )
        return github_installation

    except IntegrityError:
        await db.rollback()

        # Handle a concurrent request that connected it first.
        existing_installation = await get_github_installation_by_organization(
            db, organization_id
        )

        if existing_installation:
            return existing_installation

        raise HTTPException(
            status_code=409,
            detail="Github installation is already connected to an organization",
        )

    except Exception as error:
        logger.exception("Failed to connect GitHub installation")
        raise HTTPException(
            status_code=500,
            detail="Failed to connect github installation",
        ) from error



@router.get(
    "/{organization_id}/github/repositories",
)
async def get_accessible_github_repositories_route(
    organization_id: int,
    db: AsyncSession = Depends(get_db),
):
    installation = await get_github_installation_by_organization(
        db,
        organization_id,
    )

    if not installation:
        raise HTTPException(
            status_code=404,
            detail="GitHub installation not connected to this organization",
        )

    try:
        github_repositories = await get_installation_repositories(
            installation.installation_id,
        )

        return [
            {
                "github_repo_id": repo["id"],
                "name": repo["name"],
                "full_name": repo["full_name"],
                "html_url": repo["html_url"],
                "clone_url": repo["clone_url"],
                "default_branch": repo["default_branch"],
                "is_private": repo["private"],
            }
            for repo in github_repositories
        ]

    except Exception as error:
        logger.exception(
            "Failed to fetch GitHub repositories for organization_id=%s",
            organization_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to fetch accessible GitHub repositories",
        ) from error