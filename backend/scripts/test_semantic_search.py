
import asyncio

from app.core.database import AsyncSessionLocal
from app.services.retrieval.semantic_search import semantic_search


async def main() -> None:
    query = "Where is the owner information retrieved and updated?"

    async with AsyncSessionLocal() as db:
        response = await semantic_search(
            db=db,
            repository_id=3,
            ingestion_id=26,
            query=query,
            top_k=10,
            min_similarity=0.0,
        )

    print("\n========== SEMANTIC SEARCH ==========")
    print(f"Repository ID : {response.repository_id}")
    print(f"Ingestion ID  : {response.ingestion_id}")
    print(f"Query         : {response.query}")
    print(f"Model         : {response.model}")
    print(f"Results       : {response.results_count}")

    for index, item in enumerate(response.results, start=1):
        print(f"\n---------- RESULT {index} ----------")
        print(f"File       : {item.file_path}")
        print(f"Language   : {item.language}")
        print(f"Symbol     : {item.qualified_name or item.symbol_name}")
        print(f"Type       : {item.symbol_type}")
        print(f"Lines      : {item.start_line}-{item.end_line}")
        print(f"Similarity : {item.similarity:.4f}")
        print(f"Chunk ID   : {item.chunk_id}")
        print(f"Content    :\n{item.content[:500]}")

    if not response.results:
        raise RuntimeError("Semantic search returned no results.")

    print("\nSemantic retrieval test completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
