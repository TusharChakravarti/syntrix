
import asyncio

from app.core.neo4j import connect_neo4j, close_neo4j

from app.services.investigation.nodes import (
    retrieve_code_context,
    enrich_code_context_with_graph,
    investigate_code,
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
        print("\n========== RETRIEVAL ==========")
        state.update(await retrieve_code_context(state))

        print("Results:", len(state["hybrid_results"]))

        print("\n========== GRAPH ENRICHMENT ==========")
        state.update(await enrich_code_context_with_graph(state))

        print(
            "Enriched results:",
            len(state["graph_enriched_results"]),
        )

        print("\n========== GEMINI INVESTIGATION ==========")
        state.update(await investigate_code(state))

        print("\nStatus:", state["status"])
        print(
            "Citation validation:",
            state["citation_validation_passed"],
        )
        print(
            "Cited evidence:",
            state["cited_evidence_ids"],
        )
        print(
            "Invalid citations:",
            state["invalid_citation_ids"],
        )

        print("\n========== INVESTIGATION REPORT ==========")
        print(state["report"])

        print("\n========== METADATA ==========")
        print(state["metadata"])

    finally:
        await close_neo4j()


if __name__ == "__main__":
    asyncio.run(main())
