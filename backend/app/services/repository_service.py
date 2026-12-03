from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.repository import Repository



async def save_repository(
        db:AsyncSession,
        organization_id:int,
        github_repo:dict


):


    try:
        result = await db.execute(
            select(Repository).where(Repository.github_repo_id == github_repo["id"])
        )
    
        existing_repository = result.scalar_one_or_none()
    
        if existing_repository:
           if existing_repository.organization_id != organization_id:
               raise ValueError(
                   "Repository is already connected to another organization"
               )
           return existing_repository
          
        repository = Repository(
            organization_id  = organization_id,
            github_repo_id = github_repo["id"],
            name  = github_repo["name"],
            full_name = github_repo["full_name"],
            html_url= github_repo["html_url"],
            clone_url = github_repo["clone_url"],
        
            default_branch =github_repo["default_branch"] or "main",
        
            is_private = github_repo["private"]

          
        )
        db.add(repository)

        await db.commit()
        await db.refresh(repository)


        return repository
    except Exception:
        await db.rollback()
        raise
    

async def get_repository(
        db:AsyncSession,
        repository_id:int

):
    return await db.get(Repository,repository_id)

async def get_organization_repositories(
        db:AsyncSession,
        organization_id:int
):
    result = await db.execute(
        select(Repository).where(
            Repository.organization_id == organization_id
        )
    )

    return result.scalars().all()