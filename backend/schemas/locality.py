
from pydantic import BaseModel, Field


class LocalityCandidate(BaseModel):

    locality_name: str
    city: str
    reason: str

    evidence_urls: list[str] = Field(
        default_factory=list
    )


class LocalityDiscoveryResult(BaseModel):

    city: str

    candidates: list[LocalityCandidate] = Field(
        default_factory=list
    )
