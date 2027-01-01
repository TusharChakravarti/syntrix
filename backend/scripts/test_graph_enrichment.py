
import asyncio

from app.core.database import AsyncSessionLocal

from app.services.retrieval.hybrid_search import (
    hybrid_search,
)

from app.services.retrieval.graph_enrichment import (
    enrich_hybrid_results_with_graph,
)

from app.core.neo4j import connect_neo4j, close_neo4j


async def main():
    await connect_neo4j()

    try:
        async with AsyncSessionLocal() as db:
            hybrid_response = await hybrid_search(
                db=db,
                repository_id=3,
                ingestion_id=26,
                query="Where is the owner information retrieved and updated?",
                top_k=10,
                candidate_k=20,
            )

            response = await enrich_hybrid_results_with_graph(
                db=db,
                hybrid_response=hybrid_response,
                max_relationships_per_symbol=25,
            )

            print("\n========== GRAPH ENRICHMENT ==========")
            print(f"Repository ID          : {response.repository_id}")
            print(f"Ingestion ID           : {response.ingestion_id}")
            print(f"Query                  : {response.query}")
            print(f"Fused results          : {response.fused_results_count}")
            print(f"Graph-enriched chunks  : {response.graph_enriched_chunks}")
            print(f"Graph nodes found      : {response.graph_nodes_found}")
            print(f"Graph relationships    : {response.graph_relationships_found}")

            for rank, item in enumerate(response.results, start=1):
                print(f"\n--- Result {rank} ---")
                print(f"File       : {item.file_path}")
                print(f"Symbol     : {item.qualified_name or item.symbol_name}")
                print(f"Lines      : {item.start_line}-{item.end_line}")

                context = item.graph_context

                if context is None:
                    print("Graph      : Not available")
                    continue

                print(f"Graph ID   : {context.seed_graph_id}")
                print(f"Node type  : {context.seed_node_type}")
                print(f"Relationships found: {context.relationships_count}")

                for relationship in context.relationships:
                    neighbor = relationship.neighbor

                    display_name = (
                        neighbor.qualified_name
                        or neighbor.name
                        or neighbor.file_path
                        or "Unknown"
                    )

                    print(
                        f"  {relationship.direction.upper()} "
                        f"{relationship.relationship_type} "
                        f"-> {neighbor.node_type}: {display_name}"
                    )

                    
                    if neighbor.file_path:
                        print(f"     File: {neighbor.file_path}")

                if context.truncated:
                    print("  [Relationship list truncated]")

    finally:
        await close_neo4j()


if __name__ == "__main__":
    asyncio.run(main())