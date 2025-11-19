"""
Pydantic models for inter-agent state
CRITICAL: All state must use these models for serialization safety
"""
from typing import Any, Dict, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, validator
import hashlib
import json


class Intent(BaseModel):
    """User intent/query"""
    query: str
    context: str = "general"
    required_fields: List[str] = Field(default_factory=list)
    filters: Dict[str, Any] = Field(default_factory=dict)
    max_sources: int = 10
    max_records: int = 100


class CandidateSource(BaseModel):
    """Discovered source candidate"""
    name: str
    url: str
    source_type: str  # "api", "html", "json", "dataset"
    trust_score: float = 0.7
    metadata: Dict[str, Any] = Field(default_factory=dict)  # ✅ Changed from 'meta'
    probe_status: Optional[int] = None
    probe_headers: Dict[str, str] = Field(default_factory=dict)
    has_json_ld: bool = False
    has_schema_org: bool = False
    discovered_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class FilteredCandidateSource(BaseModel):
    """Verified source after filtering"""
    source: CandidateSource
    expected_fields: List[str]
    sample_data: Optional[Dict[str, Any]] = None
    verification_score: float
    verification_notes: str = ""


class ExtractedRecord(BaseModel):
    """Raw extracted data record"""
    fields: Dict[str, Any]
    source_url: str
    source_name: str
    scraped_at: datetime = Field(default_factory=datetime.utcnow)
    data_hash: str = ""
    raw_payload_link: Optional[str] = None
    extraction_method: str = "unknown"  # "api", "html", "playwright"
    
    def __init__(self, **data):
        super().__init__(**data)
        if not self.data_hash:
            self.data_hash = self._compute_hash()
    
    def _compute_hash(self) -> str:
        """Compute deterministic hash of fields"""
        canonical = json.dumps(self.fields, sort_keys=True)
        return hashlib.sha256(canonical.encode()).hexdigest()[:16]


class VerifiedRecord(BaseModel):
    """Validated and scored record"""
    record: ExtractedRecord
    confidence: float
    consensus_score: float
    trust_weight: float
    verifier_bonus: float
    supporting_sources: List[str] = Field(default_factory=list)
    needs_review: bool = False
    publish_to_rag: bool = False
    neon_id: Optional[int] = None
    vector_id: Optional[str] = None
    
    @validator("confidence")
    def validate_confidence(cls, v):
        """Ensure confidence is in valid range"""
        return max(0.0, min(1.0, v))


class AgentState(BaseModel):
    """
    Shared state passed between agents
    CRITICAL: Must be serializable/deserializable via parse_obj
    """
    task_id: str
    trace_id: str
    intent: Intent
    
    # Pipeline data
    candidate_sources: List[CandidateSource] = Field(default_factory=list)
    filtered_sources: List[FilteredCandidateSource] = Field(default_factory=list)
    extracted_records: List[ExtractedRecord] = Field(default_factory=list)
    verified_records: List[VerifiedRecord] = Field(default_factory=list)
    
    # Execution tracking
    current_agent: str = "supervisor"
    agent_trace: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: str = "running"  # "running", "complete", "failed", "needs_review"
    
    class Config:
        arbitrary_types_allowed = True
    
    def update_agent(self, agent_name: str):
        """Update current agent and timestamp"""
        self.current_agent = agent_name
        self.updated_at = datetime.utcnow()
    
    def add_error(self, error: str):
        """Add error message"""
        self.errors.append(error)
        self.updated_at = datetime.utcnow()
    
    def add_warning(self, warning: str):
        """Add warning message"""
        self.warnings.append(warning)
        self.updated_at = datetime.utcnow()
    
    def mark_complete(self):
        """Mark task as complete"""
        self.status = "complete"
        self.updated_at = datetime.utcnow()
    
    def mark_failed(self):
        """Mark task as failed"""
        self.status = "failed"
        self.updated_at = datetime.utcnow()


class ProvenanceRecord(BaseModel):
    """Provenance tracking for audit trail"""
    record_id: int
    source_url: str
    source_name: str
    extracted_at: datetime
    confidence: float
    consensus_sources: List[str]
    verification_method: str
    raw_data_link: Optional[str] = None