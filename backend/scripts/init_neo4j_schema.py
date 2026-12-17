
import asyncio

from app.core.neo4j import connect_neo4j, close_neo4j
from app.core.neo4j_schema import ensure_graph_schema

async def main():
    try:
        await connect_neo4j()
        await ensure_graph_schema()
        print("Neo4j graph schema initialized successfully.")


    finally:
        await close_neo4j()


if __name__ == "__main__":
    asyncio.run(main())
