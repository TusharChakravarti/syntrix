
from langgraph.graph import END, START, StateGraph

from app.services.investigation.state import InvestigationState

from app.services.investigation.nodes import (
    retrieve_code_context,
    enrich_code_context_with_graph,
    investigate_code,
    validate_investigation_evidence,
    verify_investigation_claims,
    mark_insufficient_evidence,
)


def route_after_retrieval(
    state: InvestigationState,
) -> str:

    if not state.get("hybrid_results"):
        return "insufficient_evidence"

    return "enrich"


def route_after_enrichment(
    state: InvestigationState,
) -> str:

    if not state.get("graph_enriched_results"):
        return "insufficient_evidence"

    return "investigate"


def route_after_validation(
    state: InvestigationState,
) -> str:

    if not state.get("citation_validation_passed"):
        return "end"

    return "verify"


def route_after_verification(
    state: InvestigationState,
) -> str:

    if state.get("status") == "verification_failed":
        return "end"

    return "end"


def build_investigation_graph():

    workflow = StateGraph(InvestigationState)

    workflow.add_node("retrieve", retrieve_code_context)
    workflow.add_node("enrich", enrich_code_context_with_graph)
    workflow.add_node("investigate", investigate_code)
    workflow.add_node("validate", validate_investigation_evidence)
    workflow.add_node("verify", verify_investigation_claims)
    workflow.add_node(
        "insufficient_evidence",
        mark_insufficient_evidence,
    )

    workflow.add_edge(START, "retrieve")

    workflow.add_conditional_edges(
        "retrieve",
        route_after_retrieval,
        {
            "enrich": "enrich",
            "insufficient_evidence": "insufficient_evidence",
        },
    )

    workflow.add_conditional_edges(
        "enrich",
        route_after_enrichment,
        {
            "investigate": "investigate",
            "insufficient_evidence": "insufficient_evidence",
        },
    )

    workflow.add_edge("investigate", "validate")

    workflow.add_conditional_edges(
        "validate",
        route_after_validation,
        {
            "verify": "verify",
            "end": END,
        },
    )

    workflow.add_conditional_edges(
        "verify",
        route_after_verification,
        {
            "end": END,
        },
    )

    workflow.add_edge("insufficient_evidence", END)

    return workflow.compile()


investigation_graph = build_investigation_graph()
