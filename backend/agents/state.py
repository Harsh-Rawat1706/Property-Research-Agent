from typing import TypedDict

from backend.schemas.preferences import (
    PreferenceExtraction,
    InvestmentPreferences
)

from backend.schemas.research import (
    ResearchPlan,
    ResearchResult,
    EvidenceItem
)
from typing import Annotated
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.report import ResearchReport

from backend.schemas.locality import LocalityDiscoveryResult
from backend.schemas.price_validation import PriceValidationReport

class EstateIQState(TypedDict, total=False):

    # User input
    user_id: str
    user_query: str

    # Preference extraction and validation
    extracted_preferences: PreferenceExtraction
    preferences: InvestmentPreferences
    missing_fields: list[str]
    
    # clarification answer
    clarification_answer: str
    
    # Workflow status
    status: str
    clarification_message: str | None

    # Research planning and execution
    research_plan: ResearchPlan
    research_results: list[ResearchResult]

    # Evidence processing
    evidence_items: list[EvidenceItem]
    quality_reports: list[EvidenceQuality]

    # Final output
    report: ResearchReport

    # Error tracking
    errors: list[str]
    
    # messages 
    messages: Annotated[list[AnyMessage], add_messages]
    
    # Phase 2: Locality intelligence
    locality_discovery: LocalityDiscoveryResult
    price_validation_report: PriceValidationReport
    discovered_localities: list[str]
    validated_localities: list[str]