
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


VerificationStatus = Literal[
    "supported",
    "partially_supported",
    "unsupported",
]


class ClaimVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(
        min_length=1,
        description=(
            "The exact claim identifier supplied in the input."
        ),
    )

    status: VerificationStatus

    explanation: str = Field(
        min_length=1,
        description=(
            "Explain why the cited source code supports, "
            "partially supports, or does not support the claim."
        ),
    )

    supporting_evidence_ids: list[str] = Field(
        default_factory=list,
        description=(
            "Only evidence IDs that directly support the claim."
        ),
    )


class EvidenceVerificationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verifications: list[ClaimVerification] = Field(
        default_factory=list,
    )
