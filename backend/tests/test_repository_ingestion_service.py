
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services import repository_ingestion_service as service


class FakeIngestion:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.id = None
        self.commit_sha = None
        self.total_files = 0
        self.processed_files = 0
        self.failed_files = 0
        self.error_message = None
        self.started_at = None
        self.completed_at = None


class FakeRepositoryFile:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


@pytest.fixture
def repository():
    return SimpleNamespace(
        id=10,
        organization_id=5,
        full_name="test-owner/test-repo",
        default_branch="main",
    )


@pytest.fixture
def installation():
    return SimpleNamespace(
        installation_id=12345,
        organization_id=5,
    )


@pytest.fixture
def db():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    return session


@pytest.fixture
def patch_models(monkeypatch):
    monkeypatch.setattr(service, "RepositoryIngestion", FakeIngestion)
    monkeypatch.setattr(service, "RepositoryFile", FakeRepositoryFile)


def make_extraction_result(files=None, errors=None):
    files = files or []
    errors = errors or []

    return {
        "repository": "test-owner/test-repo",
        "branch": "main",
        "commit_sha": "abc123",
        "tree_sha": "tree123",
        "total_files": len(files) + len(errors),
        "processed_files": len(files),
        "failed_files": len(errors),
        "files": files,
        "errors": errors,
    }


@pytest.mark.asyncio
async def test_repository_not_found(db, patch_models):
    db.execute.return_value = FakeResult(None)

    with pytest.raises(ValueError, match="was not found"):
        await service.ingest_repository(db, repository_id=999)

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_github_installation_not_found(
    db,
    repository,
    patch_models,
):
    db.execute.side_effect = [
        FakeResult(repository),
        FakeResult(None),
    ]

    with pytest.raises(ValueError, match="No GitHub App installation"):
        await service.ingest_repository(db, repository_id=10)

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_successful_repository_ingestion(
    db,
    repository,
    installation,
    patch_models,
    monkeypatch,
):
    db.execute.side_effect = [
        FakeResult(repository),
        FakeResult(installation),
    ]

    async def fake_refresh(obj):
        if isinstance(obj, FakeIngestion):
            obj.id = 101

    db.refresh.side_effect = fake_refresh

    monkeypatch.setattr(
        service,
        "create_installation_access_token",
        AsyncMock(return_value="test-access-token"),
    )

    extracted_files = [
        {
            "path": "app/main.py",
            "sha": "blob123",
            "language": "python",
            "size": 500,
            "structure": {"functions": [], "classes": []},
              "source_code": "def main():\n    print('Hello')\n",
        },
        {
            "path": "app/utils.py",
            "sha": "blob456",
            "language": "python",
            "size": 300,
            "structure": {"functions": [], "classes": []},
              "source_code": "def helper():\n    return True\n",
        },  
    ]

    extraction_mock = AsyncMock(
        return_value=make_extraction_result(files=extracted_files)
    )
    monkeypatch.setattr(
        service,
        "extract_repository_files",
        extraction_mock,
    )

    result = await service.ingest_repository(
        db,
        repository_id=10,
    )

    assert result.id == 101
    assert result.status == "completed"
    assert result.branch_name == "main"
    assert result.commit_sha == "abc123"
    assert result.total_files == 2
    assert result.processed_files == 2
    assert result.failed_files == 0
    assert result.completed_at is not None

    extraction_mock.assert_awaited_once_with(
        owner="test-owner",
        repo="test-repo",
        branch="main",
        access_token="test-access-token",
    )

    db.add_all.assert_called_once()
    assert len(db.add_all.call_args.args[0]) == 2


@pytest.mark.asyncio
async def test_partial_extraction_failure(
    db,
    repository,
    installation,
    patch_models,
    monkeypatch,
):
    db.execute.side_effect = [
        FakeResult(repository),
        FakeResult(installation),
    ]

    async def fake_refresh(obj):
        if isinstance(obj, FakeIngestion):
            obj.id = 102

    db.refresh.side_effect = fake_refresh

    monkeypatch.setattr(
        service,
        "create_installation_access_token",
        AsyncMock(return_value="test-access-token"),
    )

    extracted_files = [
        {
            "path": "main.py",
            "sha": "blob123",
            "language": "python",
            "size": 500,
            "structure": {"functions": [], "classes": []},
            "source_code": "print('Hello')\n"
        }
    ]

    extraction_errors = [
        {
            "path": "broken.py",
            "error": "Unable to decode file",
        }
    ]

    monkeypatch.setattr(
        service,
        "extract_repository_files",
        AsyncMock(
            return_value=make_extraction_result(
                files=extracted_files,
                errors=extraction_errors,
            )
        ),
    )

    result = await service.ingest_repository(
        db,
        repository_id=10,
    )

    assert result.status == "completed"
    assert result.total_files == 2
    assert result.processed_files == 1
    assert result.failed_files == 1
    assert "broken.py" in result.error_message


@pytest.mark.asyncio
async def test_fatal_error_marks_ingestion_failed(
    db,
    repository,
    installation,
    patch_models,
    monkeypatch,
):
    db.execute.side_effect = [
        FakeResult(repository),
        FakeResult(installation),
    ]

    async def fake_refresh(obj):
        if isinstance(obj, FakeIngestion):
            obj.id = 103

    db.refresh.side_effect = fake_refresh

    failed_ingestion = FakeIngestion(
        repository=repository,
        status="processing",
        branch_name="main",
    )
    failed_ingestion.id = 103

    db.get.return_value = failed_ingestion

    monkeypatch.setattr(
        service,
        "create_installation_access_token",
        AsyncMock(side_effect=RuntimeError("GitHub authentication failed")),
    )

    with pytest.raises(
        RuntimeError,
        match="GitHub authentication failed",
    ):
        await service.ingest_repository(
            db,
            repository_id=10,
        )

    db.rollback.assert_awaited_once()

    assert failed_ingestion.status == "failed"
    assert failed_ingestion.completed_at is not None
    assert "GitHub authentication failed" in failed_ingestion.error_message
