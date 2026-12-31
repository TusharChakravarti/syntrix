
from __future__ import annotations

import math

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

from app.models.code_chunk import CodeChunk
from app.models.code_embedding import CodeEmbedding
from app.models.code_symbol import CodeSymbol
from app.models.repository_file import RepositoryFile
from app.models.repository_ingestion import RepositoryIngestion

from app.services.embeddings.voyage import (
    get_voyage_embeddings,
)

from app.schemas.retrieval import (
    SemanticSearchResponse,
    SemanticSearchResult,
)


async def semantic_search(
    db: AsyncSession,
    repository_id: int,
    ingestion_id: int,
    query: str,
    top_k: int = 10,
    min_similarity: float = 0.0,
) -> SemanticSearchResponse:
    """
    Retrieve semantically relevant code chunks using pgvector.

    Search is restricted to a specific repository and ingestion.
    """

    # --------------------------------------------------
    # 1. Validate inputs
    # --------------------------------------------------

    if repository_id <= 0:
        raise ValueError("repository_id must be positive.")

    if ingestion_id <= 0:
        raise ValueError("ingestion_id must be positive.")

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    query = query.strip()

    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50.")

    if not 0.0 <= min_similarity <= 1.0:
        raise ValueError(
            "min_similarity must be between 0 and 1."
        )

    # --------------------------------------------------
    # 2. Verify repository-ingestion ownership
    # --------------------------------------------------

    ingestion_result = await db.execute(
        select(RepositoryIngestion.id).where(
            RepositoryIngestion.id == ingestion_id,
            RepositoryIngestion.repository_id == repository_id,
        )
    )

    valid_ingestion = ingestion_result.scalar_one_or_none()

    if valid_ingestion is None:
        raise ValueError(
            "Ingestion does not belong to the specified repository."
        )

    # --------------------------------------------------
    # 3. Generate query embedding
    # --------------------------------------------------

    embeddings = get_voyage_embeddings()

    query_vector = await embeddings.aembed_query(query)

    if len(query_vector) != settings.voyage_embedding_dimension:
        raise RuntimeError(
            "Query embedding dimension mismatch. "
            f"Expected {settings.voyage_embedding_dimension}, "
            f"received {len(query_vector)}."
        )

    if not all(math.isfinite(value) for value in query_vector):
        raise RuntimeError(
            "Query embedding contains invalid numeric values."
        )

    # --------------------------------------------------
    # 4. Calculate cosine distance
    # --------------------------------------------------

    cosine_distance = (
        CodeEmbedding.embedding.cosine_distance(query_vector)
    )

    similarity = 1.0 - cosine_distance

    # --------------------------------------------------
    # 5. Build retrieval query
    # --------------------------------------------------

    statement = (
        select(
            CodeChunk.id.label("chunk_id"),
            CodeChunk.symbol_id,
            CodeChunk.content,
            CodeChunk.chunk_type,
            CodeChunk.start_line,
            CodeChunk.end_line,

            RepositoryFile.file_path,
            RepositoryFile.language,

            CodeSymbol.name.label("symbol_name"),
            CodeSymbol.qualified_name,
            CodeSymbol.symbol_type,

            similarity.label("similarity"),
        )
        .join(
            CodeEmbedding,
            CodeEmbedding.chunk_id == CodeChunk.id,
        )
        .join(
            RepositoryFile,
            RepositoryFile.id == CodeChunk.file_id,
        )
        .join(
            RepositoryIngestion,
            RepositoryIngestion.id == RepositoryFile.ingestion_id,
        )
        .outerjoin(
            CodeSymbol,
            CodeSymbol.id == CodeChunk.symbol_id,
        )
        .where(
            RepositoryIngestion.id == ingestion_id,
            RepositoryIngestion.repository_id == repository_id,
            CodeEmbedding.model_name == settings.voyage_model,
            similarity >= min_similarity,
        )
        .order_by(
            cosine_distance.asc()
        )
        .limit(top_k)
    )

    # --------------------------------------------------
    # 6. Execute retrieval
    # --------------------------------------------------

    result = await db.execute(statement)

    rows = result.mappings().all()

    # --------------------------------------------------
    # 7. Build structured results
    # --------------------------------------------------

    retrieved_chunks = [
        SemanticSearchResult(
            chunk_id=row["chunk_id"],
            symbol_id=row["symbol_id"],

            file_path=row["file_path"],
            language=row["language"],

            symbol_name=row["symbol_name"],
            qualified_name=row["qualified_name"],
            symbol_type=row["symbol_type"],

            chunk_type=row["chunk_type"],
            start_line=row["start_line"],
            end_line=row["end_line"],

            content=row["content"],
            similarity=float(row["similarity"]),
        )
        for row in rows
    ]

    return SemanticSearchResponse(
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        query=query,
        model=settings.voyage_model,
        results_count=len(retrieved_chunks),
        results=retrieved_chunks,
    )
