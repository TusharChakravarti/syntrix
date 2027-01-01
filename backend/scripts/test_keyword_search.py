import asyncio

from app.core.database import AsyncSessionLocal
from app.services.retrieval.keyword_search import keyword_search

async def main() -> None:
    async with AsyncSessionLocal() as db:
        response = await keyword_search(
            db=db,
            repository_id=3,
            ingestion_id=26,
            query="owner information update",
            top_k=10,
        )

        print("\n========== KEYWORD SEARCH ==========")
        print(f"Repository ID : {response.repository_id}")
        print(f"Ingestion ID  : {response.ingestion_id}")
        print(f"Query         : {response.query}")
        print(f"Index         : {response.index_name}")
        print(f"Results       : {response.results_count}")

        for rank, item in enumerate(response.results, start=1):
            print(f"\nRank          : {rank}")
            print(f"Chunk ID      : {item.chunk_id}")
            print(f"File          : {item.file_path}")
            print(f"Symbol        : {item.symbol_name}")
            print(f"Lines         : {item.start_line}-{item.end_line}")
            print(f"BM25 Score    : {item.bm25_score:.4f}")
            print(f"Content       : {item.content[:250]}")

if __name__ == "__main__":
    asyncio.run(main())