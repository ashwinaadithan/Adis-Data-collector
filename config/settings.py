"""
Configuration loader for ADIS-Core
Reads environment variables with validation and defaults
"""
import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator


class Settings(BaseSettings):
    """Global configuration settings"""
    
    # Environment
    env: str = Field(default="production", description="Environment: development|staging|production")
    debug: bool = Field(default=False, description="Debug mode")
    
    # NeonDB Configuration
    neon_database_url: str = Field(..., description="Async PostgreSQL connection string")
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=5)
    db_echo: bool = Field(default=False)
    
    # Milvus Configuration
    milvus_uri: str = Field(..., description="Milvus connection URI")
    milvus_token: str = Field(..., description="Milvus authentication token")
    milvus_collection: str = Field(default="adis_vectors")
    milvus_dimension: int = Field(default=768, ge=128, le=4096, description="Dense vector dimension (BGE-base: 768)")
    
    # Search APIs
    tavily_api_key: str = Field(..., description="Tavily search API key")
    bing_search_key: Optional[str] = Field(default=None)
    serpapi_key: Optional[str] = Field(default=None)
    
    # LLM Endpoints
    ec2_llm_endpoint: str = Field(..., description="Primary LLM endpoint")
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-3.5-turbo")
    anthropic_api_key: Optional[str] = Field(default=None)
    
    # Embedding Configuration (Hybrid: Dense + Sparse)
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2", description="Sentence-transformers model (fallback)")
    fastembed_model: str = Field(default="BAAI/bge-base-en-v1.5", description="Universal model, industry standard (768-dim)")
    embedding_dimension: int = Field(default=768, description="Dense embedding vector dimension (BGE-base: 768)")
    use_hybrid_embeddings: bool = Field(default=True, description="Use hybrid dense+sparse embeddings")
    hybrid_dense_weight: float = Field(default=0.7, ge=0.0, le=1.0, description="Weight for dense embeddings in hybrid search")
    hybrid_sparse_weight: float = Field(default=0.3, ge=0.0, le=1.0, description="Weight for sparse embeddings in hybrid search")
    
    # Playwright Configuration
    playwright_headless: bool = Field(default=True)
    playwright_concurrency: int = Field(default=3, ge=1, le=10)
    playwright_timeout: int = Field(default=12000, ge=5000)
    playwright_user_agent: str = Field(default="Mozilla/5.0 (compatible; ADIS-Core/1.0)")
    
    # Confidence & Quality
    confidence_threshold_publish: float = Field(default=0.8, ge=0.0, le=1.0)
    confidence_threshold_review: float = Field(default=0.5, ge=0.0, le=1.0)
    min_sources_consensus: int = Field(default=2, ge=1)
    default_source_trust: float = Field(default=0.7, ge=0.0, le=1.0)
    
    # Rate Limiting
    rate_limit_requests_per_minute: int = Field(default=60, ge=1)
    rate_limit_requests_per_domain: int = Field(default=10, ge=1)
    respect_robots_txt: bool = Field(default=True)
    user_agent_contact: str = Field(default="admin@adis-core.dev")
    
    # MCP Bridge
    mcp_api_host: str = Field(default="0.0.0.0")
    mcp_api_port: int = Field(default=8000, ge=1024, le=65535)
    mcp_api_token: str = Field(default="change_me_in_production")
    mcp_enable_cors: bool = Field(default=True)
    mcp_max_results: int = Field(default=50, ge=1, le=1000)
    
    # Background Workers
    db_writer_queue_size: int = Field(default=1000, ge=100)
    embedder_worker_batch_size: int = Field(default=50, ge=1, le=500)
    embedder_worker_interval: int = Field(default=5, ge=1)
    
    # Logging
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")
    trace_sampling_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    metrics_enabled: bool = Field(default=True)
    
    # Testing
    mock_network_calls: bool = Field(default=False)
    
    @field_validator("neon_database_url")
    @classmethod
    def validate_neon_url(cls, v: str) -> str:
        """Ensure NeonDB URL uses asyncpg driver - auto-convert if needed"""
        # Auto-convert postgresql:// to postgresql+asyncpg://
        if v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
            print(f"⚠️  Auto-converted database URL to use asyncpg driver")
        
        if not v.startswith("postgresql+asyncpg://"):
            raise ValueError("NEON_DATABASE_URL must use postgresql+asyncpg:// scheme")
        
        return v
    
    @field_validator("confidence_threshold_review")
    @classmethod
    def validate_thresholds(cls, v: float, info) -> float:
        """Ensure review threshold < publish threshold"""
        # Access other field values using info.data
        if "confidence_threshold_publish" in info.data:
            if v >= info.data["confidence_threshold_publish"]:
                raise ValueError("Review threshold must be less than publish threshold")
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        

# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get or create global settings instance"""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Force reload settings from environment"""
    global _settings
    _settings = Settings()
    return _settings


# Convenience exports
settings = get_settings()