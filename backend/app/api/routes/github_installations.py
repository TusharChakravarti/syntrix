from fastapi import APIRouter,HTTPException,Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.github_installation import GitHubInstallationResponse
from app.services.github_service import get_github_installations
from app.services.github_installations_service import save_github_installation