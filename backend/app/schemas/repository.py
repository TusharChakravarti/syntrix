
from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime


class RepositoryResponse(BaseModel):
    id: int
    organization_id: int
    github_repo_id: int
    name: str
    full_name: str
    html_url: str
    clone_url: str
    default_branch: str
    is_private: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RepositoryImportRequest(BaseModel):
    github_repo_ids: list[int] = Field(min_length=1)


class RepositoryIngestionRequest(BaseModel):
    branch: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )


class RepositoryIngestionResponse(BaseModel):
    id: int
    repository_id: int
    status: str
    branch_name: str | None
    commit_sha: str | None
    total_files: int
    processed_files: int
    failed_files: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
