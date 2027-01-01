
import asyncio

from app.core.neo4j import connect_neo4j, close_neo4j
from app.services.investigation.nodes import (
    retrieve_code_context,
    enrich_code_context_with_graph,
)


async def main():
    state = {
        "repository_id": 3,
        "ingestion_id": 26,
        "query": "Where is the owner information retrieved and updated?",
        "top_k": 10,
        "candidate_k": 20,
        "min_similarity": 0.0,
        "status": "pending",
        "metadata": {},
        "errors": [],
    }

    await connect_neo4j()

    try:
        print("\n========== RETRIEVAL NODE ==========")

        retrieval_output = await retrieve_code_context(state)
        state.update(retrieval_output)

        print("Status:", state["status"])
        print("Hybrid results:", len(state["hybrid_results"]))
        print("Retrieval metadata:", state["metadata"])

        print("\n========== GRAPH ENRICHMENT NODE ==========")

        graph_output = await enrich_code_context_with_graph(state)
        state.update(graph_output)

        print("Status:", state["status"])
        print(
            "Graph-enriched results:",
            len(state["graph_enriched_results"]),
        )
        print("Graph metadata:", state["metadata"])

        assert len(state["hybrid_results"]) == 10
        assert len(state["graph_enriched_results"]) == 10
        assert state["metadata"]["graph_relationships_found"] > 0

        print("\nSTATUS: SUCCESS")

    finally:
        await close_neo4j()


if __name__ == "__main__":
    asyncio.run(main())
