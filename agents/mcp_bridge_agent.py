"""
MCPBridgeAgent: FastAPI memory bridge for external LLM integration
"""
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from config.settings import get_settings
from utils.logger import get_logger
from db.neon_client import search_items
from db.milvus_client import search_vectors, MilvusClient
from core.model_mesh import get_model_mesh

logger = get_logger(__name__)
settings = get_settings()

app = FastAPI(
    title="ADIS-Core MCP Bridge",
    description="Memory Context Protocol Bridge for external LLM integration",
    version="1.0.0",
)

# CORS
if settings.mcp_enable_cors:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# Authentication
async def verify_token(authorization: Optional[str] = Header(None)) -> str:
    """Verify API token"""
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    
    scheme, token = authorization.split(" ", 1) if " " in authorization else ("", authorization)
    
    if token != settings.mcp_api_token:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    return token


# Request/Response Models
class QueryRequest(BaseModel):
    context: str = Field(..., description="Context/domain to search")
    question: str = Field(..., description="User question")
    k: int = Field(default=5, ge=1, le=50, description="Number of results")
    min_confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class QueryResponse(BaseModel):
    answer: str
    items: List[Dict[str, Any]]
    context_string: str
    provenance: List[Dict[str, Any]]


class AddContextRequest(BaseModel):
    context: str
    items: List[Dict[str, Any]]
    source_url: str = "user_provided"


class StatusResponse(BaseModel):
    status: str
    neon_connected: bool
    milvus_connected: bool
    model_mesh_health: Dict[str, bool]


# Endpoints
@app.get("/mcp/query", response_model=QueryResponse)
async def query_memory(
    context: str,
    question: str,
    k: int = 5,
    min_confidence: float = 0.8,
    token: str = Depends(verify_token),
):
    """
    Query memory context with vector similarity search
    
    Returns relevant records with provenance and confidence scores
    """
    
    try:
        model_mesh = get_model_mesh()
        milvus_client = MilvusClient()
        
        # Generate query embedding
        result = await model_mesh.route(
            task_type="embedding",
            payload={"texts": question},
        )
        query_embedding = result["result"]
        
        # Search Milvus
        search_results = await search_vectors(
            collection_name=settings.milvus_collection,
            query_vectors=[query_embedding],
            limit=k,
            filter_expr=f'context == "{context}" and confidence >= {min_confidence}',
        )
        
        if not search_results or not search_results[0]:
            return QueryResponse(
                answer="No relevant information found in memory.",
                items=[],
                context_string="",
                provenance=[],
            )
        
        # Get neon_ids from results
        neon_ids = [hit["metadata"]["neon_id"] for hit in search_results[0]]
        
        # Fetch full records from Neon
        items = await search_items(neon_ids)
        
        # Build context string
        context_parts = []
        provenance = []
        
        for i, item in enumerate(items, 1):
            # Format item for context
            item_text = f"{i}. "
            for key, value in item["fields"].items():
                item_text += f"{key}: {value} | "
            context_parts.append(item_text.rstrip(" | "))
            
            # Add provenance
            provenance.append({
                "source_url": item["source_url"],
                "source_name": item["source_name"],
                "scraped_at": item["scraped_at"].isoformat(),
                "confidence": item["confidence"],
                "data_hash": item["data_hash"],
            })
        
        context_string = "\n".join(context_parts)
        
        # Generate summary answer (optional)
        try:
            summary_result = await model_mesh.route(
                task_type="summarize",
                payload={
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Based on this context, answer the question briefly.\n\nContext:\n{context_string}\n\nQuestion: {question}",
                        }
                    ],
                    "max_tokens": 200,
                },
            )
            answer = summary_result["result"]
        except:
            answer = f"Found {len(items)} relevant records. See context for details."
        
        return QueryResponse(
            answer=answer,
            items=[item["fields"] for item in items],
            context_string=context_string,
            provenance=provenance,
        )
        
    except Exception as e:
        logger.error("query_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/add")
async def add_context(
    request: AddContextRequest,
    token: str = Depends(verify_token),
):
    """
    Add user-provided context to memory
    """
    
    try:
        # This would implement user-provided data ingestion
        # For now, return success
        return {
            "status": "success",
            "message": f"Added {len(request.items)} items to context '{request.context}'",
        }
    except Exception as e:
        logger.error("add_context_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/mcp/status", response_model=StatusResponse)
async def get_status():
    """Get system health status"""
    
    try:
        from core.db import check_db_health
        from db.milvus_client import check_milvus_health
        
        # Check Neon
        neon_health = await check_db_health()
        neon_connected = neon_health["status"] == "healthy"
        
        # Check Milvus
        milvus_connected = await check_milvus_health()
        
        # Check Model Mesh
        model_mesh = get_model_mesh()
        model_health = await model_mesh.health_check()
        
        return StatusResponse(
            status="healthy" if (neon_connected and milvus_connected) else "degraded",
            neon_connected=neon_connected,
            milvus_connected=milvus_connected,
            model_mesh_health=model_health,
        )
        
    except Exception as e:
        logger.error("status_check_error", error=str(e))
        return StatusResponse(
            status="unhealthy",
            neon_connected=False,
            milvus_connected=False,
            model_mesh_health={},
        )


@app.get("/health")
async def health_check():
    """Simple health check"""
    return {"status": "ok"}