
import asyncio

from app.core.database import AsyncSessionLocal

from app.services.retrieval.hybrid_search import (
    hybrid_search,
)


async def main() -> None:
    async with AsyncSessionLocal() as db:
        response = await hybrid_search(
            db=db,
            repository_id=3,
            ingestion_id=26,
            query="Where is the owner information retrieved and updated?",
            top_k=10,
            candidate_k=20,
        )

        print("\n========== HYBRID SEARCH ==========")

        print(f"Repository ID       : {response.repository_id}")
        print(f"Ingestion ID        : {response.ingestion_id}")
        print(f"Query               : {response.query}")

        print(
            f"Semantic candidates : "
            f"{response.semantic_results_count}"
        )

        print(
            f"Keyword candidates  : "
            f"{response.keyword_results_count}"
        )

        print(
            f"Unique fused chunks : "
            f"{response.fused_results_count}"
        )

        print(f"Final results       : {len(response.results)}")

        for rank, item in enumerate(
            response.results,
            start=1,
        ):
            print(f"\n{'=' * 55}")
            print(f"Rank                : {rank}")
            print(f"Chunk ID            : {item.chunk_id}")
            print(f"File                : {item.file_path}")
            print(f"Symbol              : {item.symbol_name}")
            print(
                f"Lines               : "
                f"{item.start_line}-{item.end_line}"
            )

            print(
                f"Semantic rank       : "
                f"{item.semantic_rank}"
            )

            print(
                f"Keyword rank        : "
                f"{item.keyword_rank}"
            )

            print(
                f"Semantic similarity : "
                f"{item.semantic_similarity}"
            )

            print(
                f"BM25 score          : "
                f"{item.bm25_score}"
            )

            print(
                f"RRF score           : "
                f"{item.rrf_score:.6f}"
            )

            print(f"Content             : {item.content[:250]}")


if __name__ == "__main__":
    asyncio.run(main())
