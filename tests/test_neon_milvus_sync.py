"""
Test Neon ↔ Milvus synchronization and two-phase commit
"""
import pytest
from unittest.mock import AsyncMock, patch
from agents.storage_agent import StorageAgent
from graph.state import AgentState, Intent, ExtractedRecord, VerifiedRecord


@pytest.mark.asyncio
async def test_two_phase_commit_success():
    """Test successful two-phase commit"""
    
    agent = StorageAgent()
    
    # Create test state
    intent = Intent(query="test", context="test")
    state = AgentState(
        task_id="test_123",
        trace_id="trace_123",
        intent=intent,
    )
    
    # Create test record
    extracted = ExtractedRecord(
        fields={"name": "Test", "rating": 9.0},
        source_url="http://test.com",
        source_name="Test Source",
    )
    
    verified = VerifiedRecord(
        record=extracted,
        confidence=0.9,
        consensus_score=0.8,
        trust_weight=0.7,
        verifier_bonus=0.1,
        publish_to_rag=True,
    )
    
    # Test persist
    with patch("agents.storage_agent.save_items") as mock_save:
        with patch("agents.storage_agent.insert_vectors") as mock_insert:
            with patch("agents.storage_agent.update_item_vector_id") as mock_update:
                
                mock_save.return_value = [123]
                mock_insert.return_value = ["vec_456"]
                
                persisted = await agent._persist_records(state, [verified])
                
                assert len(persisted) == 1
                assert persisted[0].neon_id == 123
                assert persisted[0].vector_id == "vec_456"
                
                # Verify all phases called
                mock_save.assert_called_once()
                mock_insert.assert_called_once()
                mock_update.assert_called_once_with(123, "vec_456")


@pytest.mark.asyncio
async def test_milvus_failure_retry():
    """Test retry logic when Milvus fails"""
    
    agent = StorageAgent()
    
    intent = Intent(query="test", context="test")
    state = AgentState(
        task_id="test_123",
        trace_id="trace_123",
        intent=intent,
    )
    
    extracted = ExtractedRecord(
        fields={"name": "Test"},
        source_url="http://test.com",
        source_name="Test",
    )
    
    verified = VerifiedRecord(
        record=extracted,
        confidence=0.9,
        consensus_score=0.8,
        trust_weight=0.7,
        verifier_bonus=0.0,
        publish_to_rag=True,
    )
    
    with patch("agents.storage_agent.save_items") as mock_save:
        with patch("agents.storage_agent.insert_vectors") as mock_insert:
            
            mock_save.return_value = [123]
            mock_insert.side_effect = Exception("Milvus connection failed")
            
            # Should handle gracefully
            persisted = await agent._persist_records(state, [verified])
            
            # Record saved to Neon but not Milvus
            assert len(state.warnings) > 0


@pytest.mark.asyncio
async def test_confidence_computation():
    """Test confidence formula"""
    
    agent = StorageAgent()
    
    intent = Intent(query="test", context="test")
    state = AgentState(
        task_id="test_123",
        trace_id="trace_123",
        intent=intent,
    )
    
    # Create multiple records with same hash (consensus)
    records = []
    for i in range(3):
        record = ExtractedRecord(
            fields={"name": "Test", "value": 100},
            source_url=f"http://source{i}.com",
            source_name=f"Source {i}",
        )
        records.append(record)
    
    state.extracted_records = records
    
    # Add filtered sources
    from graph.state import FilteredCandidateSource, CandidateSource
    
    for i in range(3):
        source = CandidateSource(
            name=f"Source {i}",
            url=f"http://source{i}.com",
            source_type="html",
            trust_score=0.8,
        )
        state.filtered_sources.append(
            FilteredCandidateSource(
                source=source,
                expected_fields=[],
                verification_score=0.8,
            )
        )
    
    # Compute confidence
    verified = await agent._compute_confidence(state, records[0])
    
    assert verified is not None
    assert verified.consensus_score == 1.0  # All 3 sources agree
    assert verified.confidence >= 0.8  # Should exceed publish threshold