"""
Test AgentState Pydantic serialization
"""
import pytest
from datetime import datetime
from graph.state import (
    AgentState,
    Intent,
    CandidateSource,
    ExtractedRecord,
    VerifiedRecord,
)


def test_intent_creation():
    """Test Intent model creation"""
    
    intent = Intent(
        query="test query",
        context="test",
        required_fields=["name", "rating"],
        max_sources=5,
    )
    
    assert intent.query == "test query"
    assert len(intent.required_fields) == 2


def test_agent_state_creation():
    """Test AgentState creation"""
    
    intent = Intent(query="test", context="test")
    
    state = AgentState(
        task_id="test_123",
        trace_id="trace_456",
        intent=intent,
    )
    
    assert state.task_id == "test_123"
    assert state.status == "running"
    assert len(state.errors) == 0


def test_agent_state_serialization():
    """Test AgentState dict serialization and parse_obj"""
    
    intent = Intent(query="test", context="test")
    
    state = AgentState(
        task_id="test_123",
        trace_id="trace_456",
        intent=intent,
    )
    
    # Serialize to dict
    state_dict = state.dict()
    
    # Deserialize back
    restored_state = AgentState.parse_obj(state_dict)
    
    assert restored_state.task_id == state.task_id
    assert restored_state.intent.query == state.intent.query


def test_extracted_record_hash():
    """Test automatic hash computation"""
    
    record = ExtractedRecord(
        fields={"name": "Test", "value": 123},
        source_url="http://test.com",
        source_name="Test Source",
    )
    
    assert record.data_hash != ""
    assert len(record.data_hash) == 16
    
    # Same data should produce same hash
    record2 = ExtractedRecord(
        fields={"name": "Test", "value": 123},
        source_url="http://test.com",
        source_name="Test Source",
    )
    
    assert record.data_hash == record2.data_hash


def test_verified_record_confidence_bounds():
    """Test confidence validation"""
    
    extracted = ExtractedRecord(
        fields={"name": "Test"},
        source_url="http://test.com",
        source_name="Test",
    )
    
    verified = VerifiedRecord(
        record=extracted,
        confidence=1.5,  # Over 1.0
        consensus_score=0.8,
        trust_weight=0.7,
        verifier_bonus=0.0,
    )
    
    # Should be clamped to 1.0
    assert verified.confidence == 1.0


def test_candidate_source_defaults():
    """Test CandidateSource default values"""
    
    source = CandidateSource(
        name="Test Source",
        url="http://test.com",
        source_type="html",
    )
    
    assert source.trust_score == 0.7
    assert source.has_json_ld == False
    assert source.has_schema_org == False
    assert isinstance(source.discovered_at, datetime)