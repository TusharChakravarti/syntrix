
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.neo4j import get_neo4j_driver

from app.models.code_symbol import CodeSymbol
from app.models.repository_file import RepositoryFile

from app.schemas.retrieval import (
    GraphContext,
    GraphNeighborContext,
    GraphRelationshipContext,
    GraphEnrichedHybridSearchResult,
    GraphEnrichedHybridSearchResponse,
    HybridSearchResponse,
)


DEFAULT_RELATIONSHIP_TYPES = [
    "CALLS",
    "HAS_METHOD",
    "CONTAINS_CLASS",
    "IMPORTS",
    "INHERITS",
]


def _build_neighbor_context(
    labels: list[str],
    properties: dict[str, Any],
) -> GraphNeighborContext:
    """
    Convert a Neo4j neighbor node into a structured
    response object.
    """

    node_id = properties.get("id")

    if not isinstance(node_id, int):
        node_id = None

    return GraphNeighborContext(
        node_type=(
            labels[0] if labels else "Unknown"
        ),
        graph_id=properties.get("graph_id"),
        node_id=node_id,
        name=properties.get("name"),
        qualified_name=properties.get("qualified_name"),
        file_path=properties.get("file_path"),
        start_line=properties.get("start_line"),
        end_line=properties.get("end_line"),
        properties=properties,
    )


async def enrich_hybrid_results_with_graph(
    db: AsyncSession,
    hybrid_response: HybridSearchResponse,
    max_relationships_per_symbol: int = 25,
) -> GraphEnrichedHybridSearchResponse:
    """
    Enrich hybrid retrieval results with one-hop Neo4j
    dependency and structural relationship context.

    PostgreSQL remains the source of retrieved code chunks.
    Neo4j provides additional relationship context.

    Existing retrieval results are never discarded merely
    because graph context is unavailable.
    """

    # 1. Validate inputs
    if not 1 <= max_relationships_per_symbol <= 100:
        raise ValueError(
            "max_relationships_per_symbol must be between 1 and 100."
        )

    if not hybrid_response.results:
        return GraphEnrichedHybridSearchResponse(
            **hybrid_response.model_dump(exclude={"results"}),
            results=[],
            graph_enriched_chunks=0,
            graph_nodes_found=0,
            graph_relationships_found=0,
        )

    # 2. Collect unique symbol IDs
    symbol_ids = list({
        item.symbol_id
        for item in hybrid_response.results
        if item.symbol_id is not None
    })

    graph_id_by_symbol_id: dict[int, str] = {}

    # 3. Resolve PostgreSQL symbols to Neo4j graph IDs
    if symbol_ids:
        symbol_statement = (
            select(
                CodeSymbol.id,
                CodeSymbol.graph_id,
            )
            .join(
                RepositoryFile,
                RepositoryFile.id == CodeSymbol.file_id,
            )
            .where(
                CodeSymbol.id.in_(symbol_ids),
                RepositoryFile.ingestion_id
                == hybrid_response.ingestion_id,
            )
        )

        symbol_result = await db.execute(symbol_statement)

        graph_id_by_symbol_id = {
            row.id: row.graph_id
            for row in symbol_result
            if row.graph_id
        }

    # 4. Build unique graph ID list
    graph_ids = list(dict.fromkeys(
        graph_id_by_symbol_id.values()
    ))

    graph_context_by_id: dict[str, GraphContext] = {}

    # 5. Retrieve graph neighborhoods
    if graph_ids:
        driver = get_neo4j_driver()

        query = """
        UNWIND $graph_ids AS graph_id

        MATCH (seed)
        WHERE seed.graph_id = graph_id
          AND seed.repository_id = $repository_id
          AND seed.ingestion_id = $ingestion_id

        OPTIONAL MATCH (seed)-[relationship]-(neighbor)

        WHERE type(relationship) IN $relationship_types
          AND neighbor.repository_id = $repository_id
          AND neighbor.ingestion_id = $ingestion_id

        RETURN
            graph_id AS seed_graph_id,
            labels(seed) AS seed_labels,
            collect(
                CASE
                    WHEN relationship IS NULL THEN NULL
                    ELSE {
                        relationship_type: type(relationship),

                        direction:
                            CASE
                                WHEN startNode(relationship) = seed
                                THEN "outgoing"
                                ELSE "incoming"
                            END,

                        relationship_properties:
                            properties(relationship),

                        neighbor_labels:
                            labels(neighbor),

                        neighbor_properties:
                            properties(neighbor)
                    }
                END
            ) AS relationships
        """

        async with driver.session() as session:
            result = await session.run(
                query,
                graph_ids=graph_ids,
                repository_id=hybrid_response.repository_id,
                ingestion_id=hybrid_response.ingestion_id,
                relationship_types=DEFAULT_RELATIONSHIP_TYPES,
            )

            async for record in result:
                seed_graph_id = record["seed_graph_id"]
                seed_labels = record["seed_labels"] or []

                raw_relationships = (
                    record["relationships"] or []
                )

                relationships = []

                for raw in raw_relationships:
                    if raw is None:
                        continue

                    neighbor = _build_neighbor_context(
                        labels=raw["neighbor_labels"] or [],
                        properties=dict(
                            raw["neighbor_properties"] or {}
                        ),
                    )

                    relationships.append(
                        GraphRelationshipContext(
                            relationship_type=raw[
                                "relationship_type"
                            ],
                            direction=raw["direction"],
                            neighbor=neighbor,
                            properties=dict(
                                raw["relationship_properties"] or {}
                            ),
                        )
                    )

                # 6. Keep the context bounded
                relationships_count = len(relationships)

                relationships = relationships[
                    :max_relationships_per_symbol
                ]

                graph_context_by_id[seed_graph_id] = (
                    GraphContext(
                        seed_graph_id=seed_graph_id,
                        seed_node_type=(
                            seed_labels[0]
                            if seed_labels
                            else "Unknown"
                        ),
                        relationships_count=relationships_count,
                        relationships=relationships,
                        truncated=(
                            relationships_count
                            > max_relationships_per_symbol
                        ),
                    )
                )

    # 7. Attach graph context to original search results
    enriched_results = []

    graph_relationships_found = 0

    for item in hybrid_response.results:
        graph_id = (
            graph_id_by_symbol_id.get(item.symbol_id)
            if item.symbol_id is not None
            else None
        )

        graph_context = (
            graph_context_by_id.get(graph_id)
            if graph_id is not None
            else None
        )

        if graph_context is not None:
            graph_relationships_found += len(
                graph_context.relationships
            )

        enriched_results.append(
            GraphEnrichedHybridSearchResult(
                **item.model_dump(),
                graph_context=graph_context,
            )
        )

    # 8. Calculate summary statistics
    enriched_chunks = sum(
        1
        for item in enriched_results
        if item.graph_context is not None
    )

    graph_nodes_found = len(graph_context_by_id)

    # 9. Return enriched response
    return GraphEnrichedHybridSearchResponse(
        **hybrid_response.model_dump(exclude={"results"}),
        results=enriched_results,
        graph_enriched_chunks=enriched_chunks,
        graph_nodes_found=graph_nodes_found,
        graph_relationships_found=graph_relationships_found,
    )
