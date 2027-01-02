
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

        print(f"Classes:      {stats['classes']}")
        print(f"Functions:    {stats['functions']}")
        print(f"Methods:      {stats['methods']}")

        print("\n--- CALL RELATIONSHIPS ---")
        print(f"Total calls:       {stats['total_calls']}")
        print(f"Resolved calls:    {stats['resolved_calls']}")
        print(f"CALLS created:     {stats['calls_created']}")
        print(f"Missing endpoints: {stats['missing_call_endpoints']}")

        print("\n--- IMPORT RELATIONSHIPS ---")
        print(f"Total imports:       {stats['total_imports']}")
        print(f"Resolved imports:    {stats['resolved_imports']}")
        print(f"Unresolved imports:  {stats['unresolved_imports']}")
        print(f"Ambiguous imports:   {stats['ambiguous_imports']}")
        print(f"External imports:    {stats['external_imports']}")
        print(f"IMPORTS created:     {stats['imports_created']}")
        print(f"Missing endpoints:   {stats['missing_import_endpoints']}")

        print("\n--- INHERITANCE RELATIONSHIPS ---")
        print(f"Total candidates:    {stats['total_inheritance_candidates']}")
        print(f"Resolved:            {stats['resolved_inheritances']}")
        print(f"Unresolved:          {stats['unresolved_inheritances']}")
        print(f"Ambiguous:           {stats['ambiguous_inheritances']}")
        print(f"INHERITS created:    {stats['inheritances_created']}")
        print(f"Missing endpoints:   {stats['missing_inheritance_endpoints']}")
        print(f"External:            {stats['external_inheritances']}")

        print(f"Missing callers:    {stats['missing_callers']}")
        print(f"Missing targets:    {stats['missing_targets']}")
        print(f"Missing source:     {stats['missing_source_files']}")
        print(f"Call rows built:    {stats['call_rows_built']}")
        print(f"Neo4j missing:      {stats['missing_neo4j_endpoints']}")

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
