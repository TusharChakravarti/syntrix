from sqlalchemy.ext.asyncio import AsyncSession
from app.models.github_installation import GitHubInstallation

async def save_github_installation(
        db:AsyncSession,
        organization_id:int,
        installation:dict
):
    try:
        github_installation = GitHubInstallation(
            installation_id= installation["id"],
            organization_id = organization_id,
            account_login = installation["account"]["login"],
            account_type = installation["account"]["type"]

        )

        db.add(github_installation)

        await db.commit()

        await db.refresh(github_installation)

        return github_installation

    except Exception:
        await db.rollback()
        raise