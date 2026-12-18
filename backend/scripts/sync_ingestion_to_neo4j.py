
import argparse
import asyncio

from app.core.database import AsyncSessionLocal, engine
from app.core.neo4j import connect_neo4j, close_neo4j
from app.services.graph_ingestion import sync_ingestion_to_neo4j


async def main(ingestion_id: int) -> None:
    try:
        await connect_neo4j()

        async with AsyncSessionLocal() as db:
            stats = await sync_ingestion_to_neo4j(
                db=db,
                ingestion_id=ingestion_id,
            )

        print("Neo4j graph synchronization completed.")
        print(f"Repositories: {stats['repositories']}")
        print(f"Ingestions:   {stats['ingestions']}")
        print(f"Files:        {stats['files']}")

    finally:
        await close_neo4j()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "ingestion_id",
        type=int,
        help="PostgreSQL repository ingestion ID",
    )
    args = parser.parse_args()

    asyncio.run(main(args.ingestion_id))
