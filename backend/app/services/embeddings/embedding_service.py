

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.code_chunk import CodeChunk
from app.models.code_embedding import CodeEmbedding
from app.models.repository_file import RepositoryFile
from app.services.embeddings.voyage import get_voyage_embeddings


# Conservative limits for VoyageAI's reduced free-tier rate limits.
MAX_ESTIMATED_TOKENS_PER_REQUEST = 1500
MIN_SECONDS_BETWEEN_REQUESTS = 22


def _estimate_chunk_tokens(chunk: CodeChunk) -> int:
    """Use the stored estimate, falling back to approximately 4 chars/token."""
    token_count = getattr(chunk, "token_count", None)

    if token_count and token_count > 0:
        return int(token_count)

    return max(1, math.ceil(len(chunk.content or "") / 4))


def _build_token_bounded_batches(
    chunks: list[CodeChunk],
) -> list[list[CodeChunk]]:
    """Build batches without exceeding the estimated token budget."""
    batches: list[list[CodeChunk]] = []
    current_batch: list[CodeChunk] = []
    current_tokens = 0

    for chunk in chunks:
        chunk_tokens = _estimate_chunk_tokens(chunk)

        if (
            current_batch
            and current_tokens + chunk_tokens
            > MAX_ESTIMATED_TOKENS_PER_REQUEST
        ):
            batches.append(current_batch)
            current_batch = []
            current_tokens = 0

        current_batch.append(chunk)
        current_tokens += chunk_tokens

    if current_batch:
        batches.append(current_batch)

    return batches


async def generate_embeddings_for_ingestion(
    db: AsyncSession,
    ingestion_id: int,
) -> dict[str, Any]:

    if not isinstance(ingestion_id, int) or ingestion_id <= 0:
        raise ValueError("ingestion_id must be a positive integer.")

    if settings.voyage_embedding_dimension <= 0:
        raise ValueError("Embedding dimension must be greater than zero.")

    model_name = settings.voyage_model
    dimensions = settings.voyage_embedding_dimension

    result = await db.execute(
        select(CodeChunk)
        .join(
            RepositoryFile,
            RepositoryFile.id == CodeChunk.file_id,
        )
        .where(RepositoryFile.ingestion_id == ingestion_id)
        .order_by(CodeChunk.id)
    )

    chunks = list(result.scalars().all())

    stats: dict[str, Any] = {
        "ingestion_id": ingestion_id,
        "model": model_name,
        "dimensions": dimensions,
        "chunks_seen": len(chunks),
        "embeddings_created": 0,
        "embeddings_skipped": 0,
        "empty_chunks_skipped": 0,
        "batches_processed": 0,
        "batches_total": 0,
    }

    if not chunks:
        return stats

    existing_result = await db.execute(
        select(CodeEmbedding.chunk_id).where(
            CodeEmbedding.chunk_id.in_(
                [chunk.id for chunk in chunks]
            ),
            CodeEmbedding.model_name == model_name,
        )
    )

    existing_chunk_ids = set(existing_result.scalars().all())

    pending_chunks: list[CodeChunk] = []

    for chunk in chunks:
        if chunk.id in existing_chunk_ids:
            stats["embeddings_skipped"] += 1
        elif not chunk.content or not chunk.content.strip():
            stats["empty_chunks_skipped"] += 1
        else:
            pending_chunks.append(chunk)

    if not pending_chunks:
        return stats

    batches = _build_token_bounded_batches(pending_chunks)
    stats["batches_total"] = len(batches)

    embeddings = get_voyage_embeddings()

    last_request_started_at: float | None = None

    try:
        for batch in batches:

            # Enforce a conservative request-start interval.
            if last_request_started_at is not None:
                elapsed = time.monotonic() - last_request_started_at

                remaining_wait = (
                    MIN_SECONDS_BETWEEN_REQUESTS - elapsed
                )

                if remaining_wait > 0:
                    await asyncio.sleep(remaining_wait)

            last_request_started_at = time.monotonic()

            texts = [chunk.content for chunk in batch]

            vectors = await embeddings.aembed_documents(texts)

            if len(vectors) != len(batch):
                raise RuntimeError(
                    "Embedding provider returned an unexpected "
                    "number of vectors."
                )

            new_records: list[CodeEmbedding] = []

            for chunk, vector in zip(batch, vectors):
                if len(vector) != dimensions:
                    raise RuntimeError(
                        f"Invalid embedding dimension for chunk "
                        f"{chunk.id}: expected {dimensions}, "
                        f"received {len(vector)}."
                    )

                new_records.append(
                    CodeEmbedding(
                        chunk_id=chunk.id,
                        model_name=model_name,
                        embedding=vector,
                    )
                )

            db.add_all(new_records)

            await db.flush()
            await db.commit()

            stats["embeddings_created"] += len(new_records)
            stats["batches_processed"] += 1

    except Exception:
        await db.rollback()
        raise

    return stats
