import asyncio

from app.core.database import AsyncSessionLocal
from app.services.github_service import(
    get_github_installations,
    get_installation_repositories
)
from app.services.repository_service import save_repository

async def main():
    installations = await get_github_installations()
    installation_id = installations[0]["id"]

    repositories = await get_installation_repositories(
        installation_id
    )

    async with AsyncSessionLocal() as db:
        for github_repo in repositories:
            repository = await save_repository(
                db = db,
                organization_id=8,
                github_repo = github_repo
            )

        print("Repository ID:",repository.id)
        print("Repository:",repository.full_name)






asyncio.run(main())