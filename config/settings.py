from pydantic_settings import BaseSettings
from functools import lru_cache
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    # Database (Neon)
    neon_database_url: str = os.getenv("NEON_DATABASE_URL", "postgresql+asyncpg://user:password@localhost/dbname")
    db_pool_size: int = 20
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_echo: bool = False
    db_writer_queue_size: int = 1000
    
    # Vector DB (Milvus)
    milvus_uri: str = os.getenv("MILVUS_URI", "http://localhost:19530")
    milvus_token: str = ""
    milvus_collection: str = "Adis1"
    milvus_dimension: int = 768
    
    # LLM & AI
    ec2_llm_endpoint: str = os.getenv("EC2_LLM_ENDPOINT", "http://localhost:8000/v1")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = "gpt-3.5-turbo"
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")
    
    # Embeddings
    fastembed_model: str = "BAAI/bge-base-en-v1.5"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 768
    use_hybrid_embeddings: bool = True
    hybrid_dense_weight: float = 0.7
    hybrid_sparse_weight: float = 0.3
    embedder_worker_batch_size: int = 50
    embedder_worker_interval: int = 5
    
    # Scraper & Browser
    playwright_concurrency: int = 5
    playwright_headless: bool = True
    playwright_timeout: int = 12000
    playwright_user_agent: str = "Mozilla/5.0 (compatible; ADIS-Core/1.0)"
    user_agent_contact: str = "admin@adis-core.dev"
    respect_robots_txt: bool = True
    
    # Rate Limiting
    rate_limit_requests_per_minute: int = 60
    rate_limit_requests_per_domain: int = 10
    
    # Confidence & Trust
    confidence_threshold_review: float = 0.5
    confidence_threshold_publish: float = 0.8
    min_sources_consensus: int = 2
    default_source_trust: float = 0.7
    
    # MCP Server
    mcp_api_host: str = "0.0.0.0"
    mcp_api_port: int = 8000
    mcp_api_token: str = "change_me_in_production"
    mcp_enable_cors: bool = True
    mcp_max_results: int = 50
    port: int = 8000
    host: str = "0.0.0.0"
    
    # System
    env: str = "production"
    debug: bool = False
    log_level: str = "INFO"
    log_format: str = "json"
    trace_sampling_rate: float = 1.0
    metrics_enabled: bool = True
    mock_network_calls: bool = False
    
    class Config:
        env_file = ".env"
        extra = "ignore"  # Allow extra fields in .env

@lru_cache()
def get_settings():
    return Settings()
