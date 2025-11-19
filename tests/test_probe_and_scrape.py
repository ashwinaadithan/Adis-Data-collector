"""
Integration tests for source probing and scraping
"""
import pytest
from agents.search_agent import SearchAgent
from agents.verifier_agent import VerifierAgent
from agents.collector_agent import CollectorAgent
from graph.state import AgentState, Intent, CandidateSource


@pytest.mark.asyncio
async def test_probe_source():
    """Test source probing"""
    
    agent = SearchAgent()
    
    candidate = CandidateSource(
        name="Example",
        url="https://example.com",
        source_type="html",
    )
    
    probed = await agent._probe_source(candidate)
    
    assert probed.probe_status == 200
    assert "text/html" in probed.probe_headers.get("content-type", "").lower()


@pytest.mark.asyncio
async def test_verify_json_source():
    """Test JSON source verification"""
    
    agent = VerifierAgent()
    
    json_content = '{"data": [{"name": "Test", "rating": 8.5}]}'
    
    candidate = CandidateSource(
        name="Test API",
        url="http://api.test.com",
        source_type="json",
    )
    
    result = await agent._verify_json_source(
        candidate,
        json_content,
        ["name", "rating"],
    )
    
    assert result is not None
    assert len(result.expected_fields) == 2
    assert result.verification_score > 0.5


@pytest.mark.asyncio
async def test_collect_from_json():
    """Test JSON data collection"""
    
    agent = CollectorAgent()
    
    # Mock filtered source
    from graph.state import FilteredCandidateSource
    
    candidate = CandidateSource(
        name="Test API",
        url="https://jsonplaceholder.typicode.com/posts/1",
        source_type="json",
    )
    
    filtered = FilteredCandidateSource(
        source=candidate,
        expected_fields=["title", "body"],
        verification_score=0.9,
    )
    
    records = await agent._collect_from_api(filtered, ["title", "body"], 10)
    
    assert len(records) > 0
    assert "title" in records[0].fields


@pytest.mark.asyncio
async def test_extract_fields_from_dict():
    """Test field extraction with nested access"""
    
    agent = CollectorAgent()
    
    data = {
        "name": "Test",
        "user": {
            "name": "John",
            "age": 30,
        },
        "ratings": [8, 9, 10],
    }
    
    extracted = agent._extract_fields_from_dict(
        data,
        ["name", "user.name", "user.age"],
    )
    
    assert extracted["name"] == "Test"
    assert extracted["user.name"] == "John"
    assert extracted["user.age"] == 30