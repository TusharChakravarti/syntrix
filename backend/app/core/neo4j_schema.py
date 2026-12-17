from app.core.neo4j import get_neo4j_driver

SCHEMA_STATEMENTS = [
    # Unique PostgreSQL-backed identities
    """
    CREATE CONSTRAINT repository_id_unique IF NOT EXISTS
    FOR (n:Repository)
    REQUIRE n.id IS UNIQUE
    """,
    """
    CREATE CONSTRAINT ingestion_id_unique IF NOT EXISTS
    FOR (n:Ingestion)
    REQUIRE n.id IS UNIQUE
    """,
    """
    CREATE CONSTRAINT file_id_unique IF NOT EXISTS
    FOR (n:File)
    REQUIRE n.id IS UNIQUE
    """,

    # Deterministic identities for extracted symbols
    """
    CREATE CONSTRAINT class_graph_id_unique IF NOT EXISTS
    FOR (n:Class)
    REQUIRE n.graph_id IS UNIQUE
    """,
    """
    CREATE CONSTRAINT function_graph_id_unique IF NOT EXISTS
    FOR (n:Function)
    REQUIRE n.graph_id IS UNIQUE
    """,

    # Frequently queried properties
    """
    CREATE INDEX file_path_index IF NOT EXISTS
    FOR (n:File)
    ON (n.file_path)
    """,
    """
    CREATE INDEX file_ingestion_index IF NOT EXISTS
    FOR (n:File)
    ON (n.ingestion_id)
    """,
    """
    CREATE INDEX class_qualified_name_index IF NOT EXISTS
    FOR (n:Class)
    ON (n.qualified_name)
    """,
    """
    CREATE INDEX function_qualified_name_index IF NOT EXISTS
    FOR (n:Function)
    ON (n.qualified_name)
    """,
    """
    CREATE INDEX function_ingestion_index IF NOT EXISTS
    FOR (n:Function)
    ON (n.ingestion_id)
    """,
    """
    CREATE INDEX class_ingestion_index IF NOT EXISTS
    FOR (n:Class)
    ON (n.ingestion_id)
    """,
]

async def  ensure_graph_schema() -> None:
        """
    Create Neo4j constraints and indexes if they do not exist.
    Safe to run repeatedly.
    """
        driver =  get_neo4j_driver()

        async with driver.session() as session:
            for statement in SCHEMA_STATEMENTS:
                result = await session.run(statement)
                await result.consume()
                



