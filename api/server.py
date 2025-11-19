"""
FastAPI server with MCP Bridge endpoints
"""
from fastapi import FastAPI
from contextlib import asynccontextmanager
from agents.mcp_bridge_agent import app as mcp_app
from core.db import init_db, close_db
from utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle management"""
    # Startup
    logger.info("server_starting")
    await init_db()
    
    yield
    
    # Shutdown
    logger.info("server_shutting_down")
    await close_db()


# Main app
app = FastAPI(
    title="ADIS-Core API",
    description="Agentic Data Intelligence System with MCP Bridge",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount MCP Bridge
app.mount("/", mcp_app)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "ADIS-Core",
        "version": "1.0.0",
        "endpoints": {
            "mcp_query": "/mcp/query",
            "mcp_add": "/mcp/add",
            "mcp_status": "/mcp/status",
            "health": "/health",
        },
    }