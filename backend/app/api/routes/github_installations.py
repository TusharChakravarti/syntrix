from fastapi import APIRouter,HTTPException,Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from app.models.organization import Organization
from app.api.deps import get_db
from app.schemas.github_installation import GitHubInstallationResponse
from app.services.github_service import get_github_installations
from app.services.github_installations_service import save_github_installation

router = APIRouter(prefix="/organizations",tags = ["github-installation"])


@router.post(
    "/{organization_id}/github_installations",
    response_model=GitHubInstallationResponse
)
async def connect_github_installation_route(
    organization_id:int,
    db:AsyncSession = Depends(get_db)
):
    installations = await get_github_installations()

    if not installations:
        raise HTTPException(
            status_code=404,
            detail="No Github App installation found"
        )

    installation = installations[0]
    organization = await db.get(Organization,organization_id)
    if not organization:
            raise HTTPException(
                status_code=404,
                detail = "Organization not found"
            )

    try:

        github_installation = await save_github_installation(
            db,
            organization_id,
            installation
        )
        return github_installation

    except IntegrityError:
         raise HTTPException(
              status_code=409,
              detail = "Github installation is already connected to an organization"
         )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail = "Failed to connect github installation"
        )