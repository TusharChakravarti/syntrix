from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from neo4j import AsyncManagedTransaction
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


from app.core.neo4j import get_neo4j_driver
from app.models.repository_ingestion import RepositoryIngestion

BATCH_SIZE = 500

def _isoformat(value: datetime | None) -> str | None:
  """
converts a datetime to an ISO 8601 string, and passes None through unchanged.
"""
  return value.isoformat() if value is not None else None


def _build_repository_properties(repository: Any) -> dict[str, Any]:
  return {
    "id":repository.id,
    "organization_id":repository.github_repo_id,
    "name": repository.name,
    "full_name": repository.full_name,
    "html_url": repository.html_url,
    "clone_url": repository.clone_url,
    "default_branch": repository.default_branch,
    "is_private": repository.is_private,
    "created_at": _isoformat(repository.created_at),


  }

def _build_ingestion_properties(ingestion: Any) -> dict[str, Any]:
    return {
        "id": ingestion.id,
        "repository_id": ingestion.repository_id,
        "status": ingestion.status,
        "branch_name": ingestion.branch_name,
        "commit_sha": ingestion.commit_sha,
        "started_at": _isoformat(ingestion.started_at),
        "completed_at": _isoformat(ingestion.completed_at),
        "created_at": _isoformat(ingestion.created_at),
        "total_files": ingestion.total_files,
        "processed_files": ingestion.processed_files,
        "failed_files": ingestion.failed_files,
        "error_message": ingestion.error_message,
    }

def _build_file_properties(repository_id: int, ingestion_id: int, file: Any) -> dict[str, Any]:
   return {
        "id": file.id,
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "file_path": file.file_path,
        "blob_sha": file.blob_sha,
        "language": file.language,
        "file_size": file.file_size,
        "structure_json":json.dumps(
           file.structure,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        "created_at": _isoformat(file.created_at),


   }

async def _write_graph(
      tx:AsyncManagedTransaction,
      repository:dict[str,Any],
      ingestion:dict[str,Any],
      file_batches = list[list[dict[str,Any]]]

)-> None:
   await tx.run(
      """
     MERGE (r:)
      """
   )



 