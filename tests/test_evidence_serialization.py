from datetime import datetime, timezone

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from backend.schemas.research import EvidenceItem


def test_evidence_item_checkpoint_serialization():
    evidence = EvidenceItem(
        evidence_id="evidence-1",
        task_ids=["task-1"],
        categories=["connectivity"],
        source_url="https://example.com/property",
        snippet="Sample research evidence.",
        retrieved_at=datetime.now(timezone.utc),
    )
    serializer = JsonPlusSerializer()

    restored_items = serializer.loads_typed(
        serializer.dumps_typed([evidence])
    )

    assert len(restored_items) == 1
    restored = restored_items[0]
    assert isinstance(restored, EvidenceItem)
    assert str(restored.source_url) == "https://example.com/property"
