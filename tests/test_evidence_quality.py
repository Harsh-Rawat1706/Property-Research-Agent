
from datetime import datetime, timezone

from backend.schemas.research import EvidenceItem
from backend.services.evidence_quality import (
    evaluate_evidence
)


evidence = EvidenceItem(
    evidence_id="EV_001",
    task_ids=["TASK_2"],
    categories=["infrastructure"],
    title="Delhi Infrastructure Update",
    source_url="https://example.gov.in/project",
    snippet=(
        "This is a sample infrastructure project "
        "description containing project details, "
        "planning information and development status. "
    ) * 5,
    relevance_score=0.90,
    retrieved_at=datetime.now(timezone.utc),
    published_at=datetime.now(timezone.utc)
)


quality = evaluate_evidence(evidence)

print("Evidence ID:", quality.evidence_id)
print("Source Type:", quality.source_type)
print("Source Score:", quality.source_score)
print("Freshness Score:", quality.freshness_score)
print("Completeness Score:", quality.completeness_score)
print("Total Score:", quality.total_score)
print("Quality Level:", quality.quality_level)
print("Warnings:", quality.warnings)
