
from pydantic import BaseModel, ConfigDict, Field, model_validator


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
