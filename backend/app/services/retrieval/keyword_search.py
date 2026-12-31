from __future__ import annotations

from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_chunk import CodeChunk
from app.models.code_symbol import CodeSymbol
from app.models.repository_file import RepositoryFile
from app.models.repository_ingestion import RepositoryIngestion

from app.schemas.retrieval import (
    KeywordSearchResponse,
    KeywordSearchResult,
)

BM25_INDEX_NAME = "code_chunks_content_bm25_idx"

async def keyword_search(
    db: AsyncSession,
    repository_id: int,
    ingestion_id: int,
    query: str,
    top_k: int = 10,
) -> KeywordSearchResponse:
    """
    Retrieve lexically relevant code chunks using PostgreSQL BM25.

    Search is restricted to a specific repository and ingestion.
    Results are ranked by the pg_textsearch BM25 score.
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
    # 3. Build BM25 query expression
    # --------------------------------------------------

    # Keep the index name as a SQL literal so PostgreSQL can
    # identify the corresponding BM25 index.
    bm25_query = func.to_bm25query(
        query,
        literal_column(f"'{BM25_INDEX_NAME}'"),
    )

    bm25_score = CodeChunk.content.op("<@>")(bm25_query)

    # --------------------------------------------------
    # 4. Build retrieval query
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

            bm25_score.label("bm25_score"),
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
            bm25_score < 0,
        )
        .order_by(
            bm25_score.asc()
        )
        .limit(top_k)
    )

    # --------------------------------------------------
    # 5. Execute retrieval
    # --------------------------------------------------

    result = await db.execute(statement)

    rows = result.mappings().all()

    # --------------------------------------------------
    # 6. Build structured results
    # --------------------------------------------------

    retrieved_chunks = [
        KeywordSearchResult(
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
            bm25_score=float(row["bm25_score"]),
        )
        for row in rows
    ]

    return KeywordSearchResponse(
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        query=query,
        index_name=BM25_INDEX_NAME,
        results_count=len(retrieved_chunks),
        results=retrieved_chunks,
    )