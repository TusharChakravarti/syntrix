
import asyncio
import json

from app.core.neo4j import connect_neo4j, close_neo4j
from app.services.investigation.graph import investigation_graph


async def main():
    await connect_neo4j()

    try:
        initial_state = {
            "repository_id": 3,
            "ingestion_id": 26,
            "query": (
                "Where is the owner information retrieved "
                "and updated?"
            ),
            "top_k": 10,
            "candidate_k": 20,
            "min_similarity": 0.0,
            "status": "pending",
            "errors": [],
            "metadata": {},
        }

        print("\n========== SYNTRIX INVESTIGATION ==========\n")

        result = await investigation_graph.ainvoke(
            initial_state,
            config={
                "run_name": "syntrix_end_to_end_investigation",
                "tags": ["syntrix", "end-to-end"],
            },
        )

        # --------------------------------------------------
        # 1. Investigation status
        # --------------------------------------------------

        print("Status:", result.get("status"))

        print(
            "Citation validation:",
            result.get("citation_validation_passed"),
        )

        print(
            "Evidence count:",
            len(result.get("evidence", [])),
        )

        print(
            "Cited evidence:",
            result.get("cited_evidence_ids", []),
        )

        print(
            "Invalid citations:",
            result.get("invalid_citation_ids", []),
        )

        # --------------------------------------------------
        # 2. Structured investigation report
        # --------------------------------------------------

        print("\n========== STRUCTURED REPORT ==========\n")

        print(
            json.dumps(
                result.get("structured_report", {}),
                indent=2,
                ensure_ascii=False,
            )
        )

        # --------------------------------------------------
        # 3. Citation validation details
        # --------------------------------------------------

        print("\n========== CITATION VALIDATION ==========\n")

        print(
            "Validation passed:",
            result.get("citation_validation_passed"),
        )

        print(
            "Cited evidence IDs:",
            json.dumps(
                result.get("cited_evidence_ids", []),
                indent=2,
            ),
        )

        print(
            "Invalid evidence IDs:",
            json.dumps(
                result.get("invalid_citation_ids", []),
                indent=2,
            ),
        )

        # --------------------------------------------------
        # 4. Claim-level evidence verification
        # --------------------------------------------------

        print("\n========== VERIFICATION SUMMARY ==========\n")

        verification_summary = result.get(
            "verification_summary",
            {},
        )

        print(
            json.dumps(
                verification_summary,
                indent=2,
                ensure_ascii=False,
            )
        )

        print("\n========== CLAIM VERIFICATIONS ==========\n")

        claim_verifications = result.get(
            "claim_verifications",
            [],
        )

        for item in claim_verifications:
            print(f"\nClaim ID: {item['claim_id']}")
            print(f"Status: {item['status']}")
            print(f"Claim: {item.get('claim', 'N/A')}")
            print(f"Explanation: {item['explanation']}")

            print(
                "Supporting evidence:",
                item["supporting_evidence_ids"],
            )

        # --------------------------------------------------
        # 5. Metadata
        # --------------------------------------------------

        print("\n========== METADATA ==========\n")

        print(
            json.dumps(
                result.get("metadata", {}),
                indent=2,
                ensure_ascii=False,
            )
        )

        # --------------------------------------------------
        # 6. Errors
        # --------------------------------------------------

        print("\n========== ERRORS ==========\n")

        print(
            json.dumps(
                result.get("errors", []),
                indent=2,
                ensure_ascii=False,
            )
        )

        # --------------------------------------------------
        # 7. Assertions
        # --------------------------------------------------

        print("\n========== WORKFLOW ASSERTIONS ==========\n")

        assert result.get("status") in (
            "completed",
            "completed_with_warnings",
        ), result.get("errors")

        assert result.get("citation_validation_passed") is True

        assert len(result.get("evidence", [])) > 0

        assert len(claim_verifications) > 0

        assert not result.get("invalid_citation_ids", [])

        print("[PASS] Investigation completed.")
        print("[PASS] Citation validation passed.")
        print("[PASS] Evidence was retrieved.")
        print("[PASS] Claim-level verification completed.")
        print("[PASS] No invalid citation IDs.")

    finally:
        await close_neo4j()


if __name__ == "__main__":
    asyncio.run(main())
