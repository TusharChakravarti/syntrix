
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.repository import Repository
from app.models.github_installation import GitHubInstallation
from app.models.repository_ingestion import RepositoryIngestion
from app.models.repository_file import RepositoryFile

from app.services.github_service import create_installation_access_token
from app.services.repository_file_service import extract_repository_files

from fastapi.encoders import jsonable_encoder

BATCH_SIZE = 25

async def ingest_repository(
    db: AsyncSession,
    repository_id: int,
    branch: str | None = None,
) -> RepositoryIngestion:
    """
    Ingest a GitHub repository branch:
    - Create an ingestion record.
    - Extract supported source files.
    - Persist extracted structures in batches.
    - Preserve previous ingestion history.
    """

    # 1. Find the repository.
    repository_result = await db.execute(
        select(Repository).where(Repository.id == repository_id)
    )
    repository = repository_result.scalar_one_or_none()

    if repository is None:
        raise ValueError(f"Repository {repository_id} was not found.")

    # 2. Find the GitHub App installation for its organization.
    installation_result = await db.execute(
        select(GitHubInstallation).where(
            GitHubInstallation.organization_id == repository.organization_id
        )
    )
    installation = installation_result.scalar_one_or_none()

    if installation is None:
        raise ValueError(
            f"No GitHub App installation found for repository {repository.full_name}."
        )

    # 3. Resolve and validate the repository branch.
    selected_branch = branch or repository.default_branch

    if not selected_branch:
        raise ValueError("No branch was provided and the repository has no default branch.")

    try:
        owner, repo_name = repository.full_name.split("/", 1)
    except ValueError as error:
        raise ValueError(
            f"Invalid GitHub repository name: {repository.full_name}"
        ) from error

    # 4. Create a separate ingestion record.
    ingestion = RepositoryIngestion(
        repository=repository,
        status="pending",
        branch_name=selected_branch,
    )
    db.add(ingestion)
    await db.commit()
    await db.refresh(ingestion)

    ingestion_id = ingestion.id

    # Mark the ingestion as processing.
    ingestion.status = "processing"
    ingestion.started_at = datetime.now(timezone.utc)
    await db.commit()

    try:
        # 5. Generate an installation access token.
        access_token = await create_installation_access_token(
            installation.installation_id
        )

        # 6. Extract supported repository files.
        extraction_result = await extract_repository_files(
            owner=owner,
            repo=repo_name,
            branch=selected_branch,
            access_token=access_token,
        )

        ingestion.commit_sha = extraction_result["commit_sha"]
        ingestion.total_files = extraction_result["total_files"]
        await db.commit()

        extracted_files = extraction_result["files"]
        extraction_errors = extraction_result["errors"]

        # 7. Persist files in batches.
        # Each successful batch is committed independently.
        processed_count = 0

        for start in range(0, len(extracted_files), BATCH_SIZE):
            batch = extracted_files[start : start + BATCH_SIZE]

            file_records = [
                RepositoryFile(
                    ingestion=ingestion,
                    file_path=file_data["path"],
                    blob_sha=file_data["sha"],
                    language=file_data["language"],
                    file_size=file_data["size"],
                    source_code=file_data["source_code"],
                    structure=jsonable_encoder(file_data["structure"]),
                )
                for file_data in batch
            ]

            db.add_all(file_records)

            processed_count += len(file_records)
            ingestion.processed_files = processed_count

            # Commit the batch and its progress together.
            await db.commit()

        # 8. Record individual extraction failures.
        ingestion.failed_files = len(extraction_errors)

        if extraction_errors:
            error_summaries = [
                f"{item['path']}: {item['error']}"
                for item in extraction_errors[:10]
            ]

            ingestion.error_message = "\n".join(error_summaries)

            if len(extraction_errors) > 10:
                ingestion.error_message += (
                    f"\n...and {len(extraction_errors) - 10} more errors."
                )

        # 9. Complete the ingestion.
        # Individual file failures do not make the whole run fatal.
        ingestion.status = "completed"
        ingestion.completed_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(ingestion)

        return ingestion

    except Exception as error:
        # Roll back any uncommitted database changes.
        await db.rollback()

        # Reload the ingestion because rollback expires transaction state.
        failed_ingestion = await db.get(
            RepositoryIngestion,
            ingestion_id,
        )

        if failed_ingestion is not None:
            failed_ingestion.status = "failed"
            failed_ingestion.completed_at = datetime.now(timezone.utc)
            failed_ingestion.error_message = str(error)[:4000]

            await db.commit()
            await db.refresh(failed_ingestion)

        raise