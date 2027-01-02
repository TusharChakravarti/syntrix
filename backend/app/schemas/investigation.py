


from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)



class EvidenceBackedClaim(BaseModel):
    """A claim that must be supported by retrieved code evidence."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(
        min_length=1,
        description="A concise, specific technical claim.",
    )

    evidence_ids: list[str] = Field(
        min_length=1,
        description="Evidence IDs supporting this claim, such as E1 and E3.",
    )


class InvestigationReport(BaseModel):
    """Structured output returned by the investigation LLM."""

    model_config = ConfigDict(extra="forbid")

    summary: EvidenceBackedClaim

    relevant_locations: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    dependency_analysis: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    findings: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    limitations: list[str] = Field(
        default_factory=list,
    )

    conclusion: EvidenceBackedClaim

    @model_validator(mode="after")
    def validate_report_content(self):
        if not (
            self.relevant_locations
            or self.dependency_analysis
            or self.findings
        ):
            raise ValueError(
                "Investigation must contain at least one finding."
            )

        return self
class EvidenceBackedClaim(BaseModel):
    """A claim that must be supported by retrieved code evidence."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(
        min_length=1,
        description="A concise, specific technical claim.",
    )

    evidence_ids: list[str] = Field(
        min_length=1,
        description="Evidence IDs supporting this claim, such as E1 and E3.",
    )


class InvestigationReport(BaseModel):
    """Structured output returned by the investigation LLM."""

    model_config = ConfigDict(extra="forbid")

    summary: EvidenceBackedClaim

    relevant_locations: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    dependency_analysis: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    findings: list[EvidenceBackedClaim] = Field(
        default_factory=list,
    )

    limitations: list[str] = Field(
        default_factory=list,
    )

    conclusion: EvidenceBackedClaim

    @model_validator(mode="after")
    def validate_report_content(self):
        if not (
            self.relevant_locations
            or self.dependency_analysis
            or self.findings
        ):
            raise ValueError(
                "Investigation must contain at least one finding."
            )

        return self


class InvestigationRequest(BaseModel):
    """Parameters accepted by the investigation API."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=5,
        max_length=2000,
        description="Question or problem to investigate in the repository.",
    )

    top_k: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Number of final hybrid retrieval results.",
    )

    candidate_k: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Number of candidates retrieved from each search method.",
    )

    min_similarity: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum semantic similarity threshold.",
    )

    @model_validator(mode="after")
    def validate_retrieval_limits(self):
        if self.candidate_k < self.top_k:
            raise ValueError(
                "candidate_k must be greater than or equal to top_k."
            )
        return self


InvestigationStatus = Literal[
    "pending",
    "retrieving",
    "enriching",
    "analyzing",
    "validating",
    "verifying",
    "completed",
    "completed_with_warnings",
    "insufficient_evidence",
    "verification_failed",
    "failed",
]


class InvestigationResponse(BaseModel):
    """API response containing the investigation and its evidence."""

    repository_id: int
    ingestion_id: int
    query: str

    status: InvestigationStatus

    report: InvestigationReport | None = None

    evidence: list[dict[str, Any]] = Field(
        default_factory=list,
    )

    citation_validation_passed: bool | None = None

    cited_evidence_ids: list[str] = Field(
        default_factory=list,
    )

    invalid_citation_ids: list[str] = Field(
        default_factory=list,
    )

    claim_verifications: list[dict[str, Any]] = Field(
        default_factory=list,
    )

    verification_summary: dict[str, Any] = Field(
        default_factory=dict,
    )

    metadata: dict[str, Any] = Field(
        default_factory=dict,
    )

    errors: list[str] = Field(
        default_factory=list,
    )
