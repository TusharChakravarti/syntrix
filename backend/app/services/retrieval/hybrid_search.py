
from __future__ import annotations

from app.schemas.retrieval import (
    HybridSearchResponse,
    HybridSearchResult,
)

from app.services.retrieval.semantic_search import (
    semantic_search,
)

from app.services.retrieval.keyword_search import (
    keyword_search,
)


# Standard RRF constant.
RRF_K = 60


async def hybrid_search(
    db,
    repository_id: int,
    ingestion_id: int,
    query: str,
    top_k: int = 10,
    candidate_k: int = 20,
    min_similarity: float = 0.0,
) -> HybridSearchResponse:
    """
    Combine semantic and BM25 retrieval using
    Reciprocal Rank Fusion (RRF).

    Both retrieval systems independently retrieve candidates.
    RRF combines their rankings without comparing raw scores.
    """

    # 1. Validate inputs
    if repository_id <= 0:
        raise ValueError("repository_id must be positive.")

    if ingestion_id <= 0:
        raise ValueError("ingestion_id must be positive.")

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    query = query.strip()

    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50.")

    if not 1 <= candidate_k <= 100:
        raise ValueError(
            "candidate_k must be between 1 and 100."
        )

    if top_k > candidate_k * 2:
        raise ValueError(
            "top_k cannot exceed twice candidate_k."
        )

    if not 0.0 <= min_similarity <= 1.0:
        raise ValueError(
            "min_similarity must be between 0 and 1."
        )

    # 2. Run semantic retrieval
    semantic_response = await semantic_search(
        db=db,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        query=query,
        top_k=candidate_k,
        min_similarity=min_similarity,
    )

    # 3. Run BM25 keyword retrieval
    keyword_response = await keyword_search(
        db=db,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        query=query,
        top_k=candidate_k,
    )

    # 4. Maintain one record per unique chunk
    fused: dict[int, dict] = {}

    # 5. Add semantic rankings
    for rank, item in enumerate(
        semantic_response.results,
        start=1,
    ):
        fused[item.chunk_id] = {
            "chunk_id": item.chunk_id,
            "symbol_id": item.symbol_id,
            "file_path": item.file_path,
            "language": item.language,
            "symbol_name": item.symbol_name,
            "qualified_name": item.qualified_name,
            "symbol_type": item.symbol_type,
            "chunk_type": item.chunk_type,
            "start_line": item.start_line,
            "end_line": item.end_line,
            "content": item.content,
            "semantic_rank": rank,
            "keyword_rank": None,
            "semantic_similarity": item.similarity,
            "bm25_score": None,
            "rrf_score": 1.0 / (RRF_K + rank),
        }

    # 6. Add keyword rankings and fuse
    for rank, item in enumerate(
        keyword_response.results,
        start=1,
    ):
        if item.chunk_id in fused:
            record = fused[item.chunk_id]

            record["keyword_rank"] = rank
            record["bm25_score"] = item.bm25_score

            record["rrf_score"] += (
                1.0 / (RRF_K + rank)
            )

        else:
            fused[item.chunk_id] = {
                "chunk_id": item.chunk_id,
                "symbol_id": item.symbol_id,
                "file_path": item.file_path,
                "language": item.language,
                "symbol_name": item.symbol_name,
                "qualified_name": item.qualified_name,
                "symbol_type": item.symbol_type,
                "chunk_type": item.chunk_type,
                "start_line": item.start_line,
                "end_line": item.end_line,
                "content": item.content,
                "semantic_rank": None,
                "keyword_rank": rank,
                "semantic_similarity": None,
                "bm25_score": item.bm25_score,
                "rrf_score": 1.0 / (RRF_K + rank),
            }

    # 7. Sort by combined RRF score
    ranked_results = sorted(
        fused.values(),
        key=lambda item: (
            -item["rrf_score"],
            item["chunk_id"],
        ),
    )

    # 8. Select final results
    final_results = [
        HybridSearchResult(**item)
        for item in ranked_results[:top_k]
    ]

    # 9. Return structured response
    return HybridSearchResponse(
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        query=query,
        semantic_results_count=len(
            semantic_response.results
        ),
        keyword_results_count=len(
            keyword_response.results
        ),
        fused_results_count=len(fused),
        candidate_k=candidate_k,
        final_top_k=top_k,
        results=final_results,
    )
