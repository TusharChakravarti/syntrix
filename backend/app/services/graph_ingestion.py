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
           MERGE (r:Repository {id:$id})
           SET r += $properties
      
           MERGE (i:Ingestion {id:$ingestion_id})
           set i+=$ingestion_properties
      
           MERGE (r)-[:HAS_INGESTION]-> (i)
            """,
            id = repository["id"],
            properties = repository,
            ingestion_id = ingestion["id"],
            ingestion_properties=ingestion
      
   )
   for batch in file_batches:
      await tx.run(
         """
           MATCH (i:Ingestion {id: $ingestion_id})

            UNWIND $files AS row

            MERGE (f:File {id: row.id})
            SET f += row

            MERGE (i)-[:CONTAINS_FILE]->(f)

         """,
            ingestion_id=ingestion["id"],
            files=batch,
      )
     
async def sync_ingestion_to_neo4j(
    db: AsyncSession,
    ingestion_id: int,
) -> dict[str, int]:

    """
    Synchronize one PostgreSQL repository ingestion into Neo4j.

    PostgreSQL remains the source of truth.
    Repeated calls are safe because all graph nodes use stable DB IDs.
    """

    result = await db.execute(
       select(RepositoryIngestion)
       .where(RepositoryIngestion.id==ingestion_id)
       .options(
            selectinload(RepositoryIngestion.repository),
            selectinload(RepositoryIngestion.files),
        )
    )
    ingestion_record = result.scalar_one_or_none()

    if ingestion_record is None:
        raise ValueError(f"Ingestion {ingestion_id} was not found.")

    repository_record  = ingestion_record.repository
    repository_properties = _build_repository_properties(repository_record)
    ingestion_properties = _build_ingestion_properties(ingestion_record)

    file_rows = [
        _build_file_properties(
            repository_id=repository_record.id,
            ingestion_id=ingestion_record.id,
            file=file,
        )
        for file in ingestion_record.files
    ]

    file_batches = [
        file_rows[index:index + BATCH_SIZE]
        for index in range(0, len(file_rows), BATCH_SIZE)
    ]

    driver = get_neo4j_driver()

    async with driver.session() as session:
        await session.execute_write(
            _write_graph,
            repository_properties,
            ingestion_properties,
            file_batches,
        )

    return {
        "repositories": 1,
        "ingestions": 1,
        "files": len(file_rows),
    }


    

   




 