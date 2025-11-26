"""
SQLAlchemy ORM models for NeonDB
"""
from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    Text,
    DateTime,
    JSON,
    Index,
)
from sqlalchemy.dialects.postgresql import JSONB
from core.db import Base


class Session(Base):
    """Collection sessions (like ChatGPT conversations)"""
    __tablename__ = "sessions"
    
    id = Column(String(100), primary_key=True)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Source(Base):
    """Verified data sources"""
    __tablename__ = "sources"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String(100), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    url = Column(Text, nullable=False)
    source_type = Column(String(50))  # api, html, json, dataset
    trust_score = Column(Float, default=0.7)
    probe_status = Column(Integer)
    probe_headers = Column(JSONB)
    has_json_ld = Column(Boolean, default=False)
    has_schema_org = Column(Boolean, default=False)
    meta_data = Column("metadata", JSONB)
    discovered_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_sources_task_id", "task_id"),
    )


class Item(Base):
    """Collected data items"""
    __tablename__ = "items"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String(100), nullable=False, index=True)
    session_id = Column(String(100), index=True)
    context = Column(String(500))
    fields = Column(JSONB, nullable=False)
    source_url = Column(Text)
    source_name = Column(String(500))
    data_hash = Column(String(64), unique=True, index=True)
    confidence = Column(Float, default=0.0)
    consensus_score = Column(Float, default=0.0)
    trust_weight = Column(Float, default=0.7)
    needs_review = Column(Boolean, default=False)
    published = Column(Boolean, default=False)
    extraction_method = Column(String(100))  # Increased from 32 to 100
    vector_id = Column(String(100))
    scraped_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    __table_args__ = (
        Index("idx_items_task_id", "task_id"),
        Index("idx_items_session_id", "session_id"),
        Index("idx_items_confidence", "confidence"),
    )


class Provenance(Base):
    """Data provenance tracking"""
    __tablename__ = "provenance"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(Integer, nullable=False, index=True)
    task_id = Column(String(100), nullable=False, index=True)
    source_url = Column(Text, nullable=False)
    source_name = Column(String(255))
    extraction_method = Column(String(50))
    confidence = Column(Float)
    consensus_sources = Column(JSONB)
    verification_notes = Column(Text)
    raw_data_link = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class Trace(Base):
    """LangGraph execution traces"""
    __tablename__ = "trace"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String(100), nullable=False, unique=True, index=True)
    trace_id = Column(String(100), nullable=False, index=True)
    intent = Column(JSONB)
    agent_trace = Column(JSONB)
    status = Column(String(50), index=True)
    errors = Column(JSONB)
    warnings = Column(JSONB)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime)


class Feedback(Base):
    """User feedback for trust adjustment"""
    __tablename__ = "feedback"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(Integer, index=True)
    source_id = Column(Integer, index=True)
    feedback_type = Column(String(50))
    rating = Column(Integer)
    comment = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class ModelMetric(Base):
    """Model router performance metrics"""
    __tablename__ = "model_metrics"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_name = Column(String(100), nullable=False, index=True)
    task_type = Column(String(50), nullable=False)
    latency = Column(Float)
    success = Column(Boolean)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    __table_args__ = (
        Index("idx_model_metrics_model_task", "model_name", "task_type"),
    )