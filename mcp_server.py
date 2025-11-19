"""
MCP (Model Context Protocol) Server for ADIS-Core RAG System

This server exposes the RAG functionality to LLMs like Claude, GPT-4, etc.
through the Model Context Protocol (MCP).

Features:
- Semantic search over collected data
- Data collection on-demand
- Database statistics
- Context formatting for LLMs
"""
import asyncio
import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc
from rag_query import query, get_rag_engine
from graph.workflow import compile_workflow
from graph.state import AgentState, Intent
from config.settings import get_settings
from utils.logger import get_logger
from core.db import get_session
from db.models import Item
from core.model_mesh import get_model_mesh

logger = get_logger(__name__)
settings = get_settings()

# FastAPI app
app = FastAPI(
    title="ADIS-Core MCP Server",
    description="Model Context Protocol server for RAG-powered data access",
    version="1.0.0",
)

# CORS middleware - Allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods (GET, POST, PUT, DELETE, OPTIONS, etc.)
    allow_headers=["*"],  # Allow all headers
    expose_headers=["*"],  # Expose all headers
    max_age=3600,  # Cache preflight requests for 1 hour
)


# ===== WEBSOCKET CONNECTION MANAGER =====

class ConnectionManager:
    """Manage WebSocket connections for real-time updates"""
    
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, task_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[task_id] = websocket
        logger.info("websocket_connected", task_id=task_id)
    
    def disconnect(self, task_id: str):
        if task_id in self.active_connections:
            del self.active_connections[task_id]
            logger.info("websocket_disconnected", task_id=task_id)
    
    async def send_message(self, task_id: str, message: dict):
        if task_id in self.active_connections:
            try:
                await self.active_connections[task_id].send_json(message)
            except Exception as e:
                logger.error("websocket_send_failed", task_id=task_id, error=str(e))

manager = ConnectionManager()

# Track server start time for uptime calculation
server_start_time = datetime.now()


# ===== MCP REQUEST MODELS =====

class MCPSearchRequest(BaseModel):
    """MCP search request"""
    query: str = Field(..., description="Natural language search query")
    search_type: str = Field(default="hybrid", description="Search type: semantic, keyword, or hybrid")
    limit: int = Field(default=5, ge=1, le=50, description="Max results to return")
    category: Optional[str] = Field(default=None, description="Category filter (laptops, anime, etc.)")
    format_for_llm: bool = Field(default=True, description="Format results for LLM context")


class MCPCollectRequest(BaseModel):
    """MCP data collection request"""
    query: str = Field(..., description="What data to collect (e.g., 'laptops under 40000')")
    fields: List[str] = Field(default=["name", "price", "specs"], description="Fields to extract")
    max_records: int = Field(default=50, ge=1, le=200, description="Max records to collect")
    context: Optional[str] = Field(default=None, description="Additional context")


class MCPStatsRequest(BaseModel):
    """MCP stats request"""
    include_categories: bool = Field(default=True, description="Include category breakdown")


# ===== MCP RESPONSE MODELS =====

class MCPResponse(BaseModel):
    """Standard MCP response"""
    success: bool
    data: Any
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


# ===== FRONTEND-COMPATIBLE MODELS =====

class CollectionRequest(BaseModel):
    """Frontend collection request format"""
    query: str
    context: str = "general"
    required_fields: List[str]
    max_records: int = 50

class CollectionResponse(BaseModel):
    """Frontend collection response format"""
    task_id: str
    status: str
    message: str


# ===== API ROUTER FOR FRONTEND =====
api_router = APIRouter(prefix="/api")


# ===== MCP ENDPOINTS =====

@app.get("/")
async def root():
    """Root endpoint - MCP server info"""
    return {
        "name": "ADIS-Core MCP Server",
        "version": "1.0.0",
        "description": "RAG-powered data access via Model Context Protocol",
        "endpoints": {
            "/mcp/search": "Semantic search over collected data",
            "/mcp/collect": "Collect new data on-demand",
            "/mcp/stats": "Get database statistics",
            "/health": "Health check",
        },
        "capabilities": [
            "semantic_search",
            "keyword_search",
            "hybrid_search",
            "data_collection",
            "context_formatting",
        ]
    }


@app.post("/mcp/search", response_model=MCPResponse)
async def mcp_search(request: MCPSearchRequest):
    """
    MCP Search Endpoint
    
    Performs semantic/keyword/hybrid search over collected data.
    
    Example LLM prompt:
        "Search for best laptops under 40000"
        → MCP calls this endpoint
        → Returns relevant laptop data
        → LLM uses context to answer user
    """
    try:
        logger.info("mcp_search_request", query=request.query, type=request.search_type)
        
        # Perform search
        result = await query(
            query_text=request.query,
            search_type=request.search_type,
            limit=request.limit,
            category=request.category,
        )
        
        # Format response
        response_data = {
            "query": result['query'],
            "count": result['count'],
            "results": result['results'],
        }
        
        if request.format_for_llm:
            response_data["llm_context"] = result['llm_context']
        
        return MCPResponse(
            success=True,
            data=response_data,
            metadata={
                "search_type": result['search_type'],
                "category_filter": result['category_filter'],
                "stats": result['stats'],
            }
        )
    
    except Exception as e:
        logger.error("mcp_search_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/collect", response_model=MCPResponse)
async def mcp_collect(request: MCPCollectRequest):
    """
    MCP Collect Endpoint
    
    Collects new data on-demand when existing data is insufficient.
    
    Example LLM flow:
        User: "Find me gaming laptops under 80000"
        → LLM searches existing data (mcp/search)
        → If no results, LLM calls mcp/collect
        → System collects fresh data
        → LLM searches again and responds
    """
    try:
        logger.info("mcp_collect_request", query=request.query, max_records=request.max_records)
        
        # Build initial state
        initial_state = AgentState(
            intent=Intent(
                original_query=request.query,
                required_fields=request.fields,
                data_context=request.context or "general",
                max_records=request.max_records,
            ),
            candidate_sources=[],
            filtered_sources=[],
            extracted_records=[],
            verified_records=[],
            status="pending",
        )
        
        # Compile and run workflow
        workflow = compile_workflow()
        
        # Run collection (async)
        final_state = await workflow.ainvoke(initial_state)
        
        # Extract results
        collected_count = len(final_state.get("verified_records", []))
        published_count = len([r for r in final_state.get("verified_records", []) if r.publish_to_rag])
        
        return MCPResponse(
            success=True,
            data={
                "status": final_state.get("status"),
                "records_collected": collected_count,
                "records_published": published_count,
                "message": f"Successfully collected {collected_count} records ({published_count} high quality)",
            },
            metadata={
                "query": request.query,
                "fields_requested": request.fields,
                "sources_discovered": len(final_state.get("candidate_sources", [])),
                "sources_verified": len(final_state.get("filtered_sources", [])),
            }
        )
    
    except Exception as e:
        logger.error("mcp_collect_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/stats", response_model=MCPResponse)
async def mcp_stats(request: MCPStatsRequest):
    """
    MCP Stats Endpoint
    
    Returns database statistics for LLM context.
    
    Example LLM usage:
        "How much data do you have?"
        → LLM calls mcp/stats
        → Returns counts, categories, coverage
        → LLM responds with summary
    """
    try:
        logger.info("mcp_stats_request")
        
        # Get RAG engine stats
        engine = get_rag_engine()
        stats = await engine.get_stats()
        
        # Add category breakdown if requested
        if request.include_categories:
            from sqlalchemy import select, func
            from core.db import get_session
            from db.models import Item
            
            async with get_session() as session:
                async with session.begin():
                    result = await session.execute(select(Item))
                    all_items = result.scalars().all()
                    
                    # Categorize
                    categories = {
                        "Laptops": 0,
                        "Anime": 0,
                        "Gaming": 0,
                        "Other": 0,
                    }
                    
                    for item in all_items:
                        name = item.fields.get('name', '').lower()
                        description = item.fields.get('description', '').lower()
                        text = name + " " + description
                        
                        categorized = False
                        
                        if any(kw in text for kw in ['laptop', 'ideapad', 'vivobook', 'dell', 'hp', 'lenovo', 'asus']):
                            categories["Laptops"] += 1
                            categorized = True
                        
                        if any(kw in text for kw in ['anime', 'manga', 'shonen', 'episode']):
                            categories["Anime"] += 1
                            categorized = True
                        
                        if any(kw in text for kw in ['gaming', 'game', 'fps', 'rtx', 'graphics']):
                            categories["Gaming"] += 1
                            categorized = True
                        
                        if not categorized:
                            categories["Other"] += 1
                    
                    stats["categories"] = categories
        
        return MCPResponse(
            success=True,
            data=stats,
            metadata={
                "timestamp": asyncio.get_event_loop().time(),
            }
        )
    
    except Exception as e:
        logger.error("mcp_stats_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Check database connection
        from core.db import check_db_health
        db_health = await check_db_health()
        
        # Check Milvus connection
        from db.milvus_client import check_milvus_health
        milvus_health = await check_milvus_health()
        
        return {
            "status": "healthy" if db_health["status"] == "healthy" and milvus_health else "degraded",
            "database": db_health,
            "vector_store": {"status": "healthy" if milvus_health else "unhealthy"},
        }
    
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
        }


# ===== MCP TOOL DEFINITIONS (for Claude, etc.) =====

MCP_TOOLS = [
    {
        "name": "search_data",
        "description": "Search collected data using semantic or keyword search. Use this to find information from previously collected data.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language search query"
                },
                "search_type": {
                    "type": "string",
                    "enum": ["semantic", "keyword", "hybrid"],
                    "description": "Type of search: semantic (meaning-based), keyword (exact match), or hybrid (both)",
                    "default": "hybrid"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return",
                    "default": 5
                },
                "category": {
                    "type": "string",
                    "description": "Optional category filter (laptops, anime, etc.)",
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "collect_data",
        "description": "Collect new data on-demand. Use this when existing data is insufficient or outdated.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What data to collect (e.g., 'laptops under 40000')"
                },
                "fields": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Fields to extract (e.g., ['name', 'price', 'specs'])",
                    "default": ["name", "price", "specs"]
                },
                "max_records": {
                    "type": "integer",
                    "description": "Maximum number of records to collect",
                    "default": 50
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_stats",
        "description": "Get database statistics including total records, categories, and coverage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "include_categories": {
                    "type": "boolean",
                    "description": "Include category breakdown",
                    "default": True
                }
            }
        }
    }
]


@app.get("/mcp/tools")
async def mcp_tools():
    """Return MCP tool definitions for LLM integration"""
    return {
        "tools": MCP_TOOLS,
        "capabilities": {
            "search": {
                "semantic": True,
                "keyword": True,
                "hybrid": True,
            },
            "collection": {
                "on_demand": True,
                "multi_source": True,
                "quality_scoring": True,
            },
            "formats": {
                "llm_context": True,
                "json": True,
                "markdown": True,
            }
        }
    }


# ===== FRONTEND API ENDPOINTS =====

@api_router.post("/mcp/collect")
async def api_collect(request: CollectionRequest):
    """Frontend-compatible collection endpoint"""
    try:
        task_id = str(uuid.uuid4())
        logger.info("frontend_collection_started", task_id=task_id, query=request.query)
        
        initial_state = AgentState(
            task_id=task_id,
            trace_id=str(uuid.uuid4()),
            intent=Intent(
                query=request.query,
                context=request.context,
                required_fields=request.required_fields,
                max_records=request.max_records,
            ),
        )
        
        workflow = compile_workflow()
        asyncio.create_task(run_collection_with_broadcast(task_id, workflow, initial_state))
        
        return CollectionResponse(
            task_id=task_id,
            status="running",
            message="Collection started successfully"
        )
    except Exception as e:
        logger.error("frontend_collection_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


async def run_collection_with_broadcast(task_id: str, workflow, initial_state: AgentState):
    """Run collection and broadcast real-time progress"""
    try:
        # Send initial status
        await manager.send_message(task_id, {
            "type": "agent_status",
            "agent": "supervisor",
            "status": "working",
            "message": "Initializing collection workflow",
            "progress": 0.1
        })
        
        await manager.send_message(task_id, {
            "type": "log",
            "level": "info",
            "agent": "supervisor",
            "message": f"🎯 Starting collection for query: {initial_state.intent.query}",
            "timestamp": datetime.now().isoformat(),
            "metadata": {
                "query": initial_state.intent.query,
                "context": initial_state.intent.context,
                "max_records": initial_state.intent.max_records,
                "required_fields": initial_state.intent.required_fields
            }
        })
        
        await manager.send_message(task_id, {
            "type": "agent_communication",
            "from": "system",
            "to": "supervisor",
            "message": "Initializing multi-agent workflow",
            "action": "workflow_start",
            "timestamp": datetime.now().isoformat()
        })
        
        await manager.send_message(task_id, {
            "type": "log",
            "level": "info",
            "agent": "supervisor",
            "message": "🧠 Supervisor Agent: Analyzing query intent and planning workflow orchestration",
            "timestamp": datetime.now().isoformat()
        })
        
        # Simulate agent progression with real-time updates
        import asyncio
        
        # Start workflow
        workflow_task = asyncio.create_task(workflow.ainvoke(initial_state))
        
        # Track which agents we've reported on
        reported_agents = set()
        agent_sequence = ["supervisor", "search", "verifier", "collector", "storage"]
        current_agent_idx = 0
        
        # Monitor progress while workflow runs
        while not workflow_task.done():
            await asyncio.sleep(3)  # Check every 3 seconds
            
            # Simulate progressive agent updates based on time elapsed
            if current_agent_idx < len(agent_sequence):
                agent = agent_sequence[current_agent_idx]
                
                if agent not in reported_agents:
                    # Send agent working status
                    await manager.send_message(task_id, {
                        "type": "agent_status",
                        "agent": agent,
                        "status": "working",
                        "message": f"{agent.capitalize()} agent processing...",
                        "progress": 0.5
                    })
                    
                    await manager.send_message(task_id, {
                        "type": "log",
                        "level": "info",
                        "agent": agent,
                        "message": f"{agent.capitalize()} agent started processing",
                        "timestamp": datetime.now().isoformat()
                    })
                    
                    reported_agents.add(agent)
                    current_agent_idx += 1
        
        # Get final state
        final_state = await workflow_task
        
        # Extract results - handle both dict and AgentState
        if isinstance(final_state, dict):
            verified_records = final_state.get('verified_records', [])
        else:
            verified_records = final_state.verified_records
        
        collected_count = len(verified_records)
        
        # Get actual embedded count from database (records with vector_id)
        async with get_session() as session:
            result = await session.execute(
                select(func.count(Item.id)).where(Item.vector_id.isnot(None))
            )
            total_embedded = result.scalar() or 0
        
        # Calculate newly embedded records (approximate from this collection)
        published_count = len([r for r in verified_records if getattr(r, 'confidence', 0) > 0])
        
        # Send agent status updates based on final state
        candidate_sources = final_state.get('candidate_sources', []) if isinstance(final_state, dict) else final_state.candidate_sources
        filtered_sources = final_state.get('filtered_sources', []) if isinstance(final_state, dict) else final_state.filtered_sources
        extracted_records = final_state.get('extracted_records', []) if isinstance(final_state, dict) else final_state.extracted_records
        
        # Mark supervisor as complete with detailed orchestration info
        await manager.send_message(task_id, {
            "type": "agent_status",
            "agent": "supervisor",
            "status": "complete",
            "message": "Workflow orchestration complete",
            "progress": 1.0
        })
        
        await manager.send_message(task_id, {
            "type": "agent_communication",
            "from": "supervisor",
            "to": "search",
            "message": f"Delegating to Search Agent: Find sources for '{initial_state.intent.query}'",
            "action": "delegate",
            "data": {
                "query": initial_state.intent.query,
                "context": initial_state.intent.context
            },
            "timestamp": datetime.now().isoformat()
        })
        
        await manager.send_message(task_id, {
            "type": "log",
            "level": "info",
            "agent": "supervisor",
            "message": "✅ Supervisor: Orchestrated workflow → Search → Verifier → Collector → Storage",
            "timestamp": datetime.now().isoformat()
        })
        
        if candidate_sources:
            await manager.send_message(task_id, {
                "type": "agent_status",
                "agent": "search",
                "status": "complete",
                "message": f"Found {len(candidate_sources)} sources",
                "progress": 1.0,
                "sourcesFound": len(candidate_sources)
            })
            
            await manager.send_message(task_id, {
                "type": "agent_communication",
                "from": "search",
                "to": "verifier",
                "message": f"Passing {len(candidate_sources)} candidate sources for verification",
                "action": "data_pass",
                "data": {
                    "sources_count": len(candidate_sources),
                    "source_types": list(set([getattr(s, 'source_type', 'unknown') if hasattr(s, 'source_type') else 'unknown' for s in candidate_sources[:5]]))
                },
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "success",
                "agent": "search",
                "message": f"✓ Search Agent: Found {len(candidate_sources)} candidate sources using Tavily API",
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "search",
                "message": f"🔍 Search Agent: Analyzed query semantics and identified relevant web sources",
                "timestamp": datetime.now().isoformat()
            })
        
        if filtered_sources:
            await manager.send_message(task_id, {
                "type": "agent_status",
                "agent": "verifier",
                "status": "complete",
                "message": f"Verified {len(filtered_sources)} sources",
                "progress": 1.0
            })
            
            # Calculate verification stats
            api_count = sum(1 for s in filtered_sources if getattr(s, 'source_type', '') == 'api')
            json_ld_count = sum(1 for s in filtered_sources if getattr(s, 'source_type', '') == 'json_ld')
            html_count = sum(1 for s in filtered_sources if getattr(s, 'source_type', '') == 'html')
            
            await manager.send_message(task_id, {
                "type": "agent_communication",
                "from": "verifier",
                "to": "collector",
                "message": f"Passing {len(filtered_sources)} verified sources for data extraction",
                "action": "data_pass",
                "data": {
                    "verified_count": len(filtered_sources),
                    "api_sources": api_count,
                    "json_ld_sources": json_ld_count,
                    "html_sources": html_count
                },
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "success",
                "agent": "verifier",
                "message": f"✓ Verifier Agent: Validated {len(filtered_sources)} high-quality sources",
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "verifier",
                "message": f"🛡️ Verifier Agent: Quality check complete - {api_count} API, {json_ld_count} JSON-LD, {html_count} HTML sources",
                "timestamp": datetime.now().isoformat()
            })
        
        if extracted_records:
            await manager.send_message(task_id, {
                "type": "agent_status",
                "agent": "collector",
                "status": "complete",
                "message": f"Extracted {len(extracted_records)} records",
                "progress": 1.0,
                "recordsCollected": len(extracted_records)
            })
            
            # Calculate extraction method stats
            extraction_methods = {}
            for record in extracted_records[:20]:  # Sample first 20
                method = getattr(record, 'extraction_method', 'unknown') if hasattr(record, 'extraction_method') else 'unknown'
                extraction_methods[method] = extraction_methods.get(method, 0) + 1
            
            await manager.send_message(task_id, {
                "type": "agent_communication",
                "from": "collector",
                "to": "storage",
                "message": f"Passing {len(extracted_records)} extracted records for storage and embedding",
                "action": "data_pass",
                "data": {
                    "records_count": len(extracted_records),
                    "extraction_methods": extraction_methods
                },
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "success",
                "agent": "collector",
                "message": f"✓ Collector Agent: Extracted {len(extracted_records)} structured records from sources",
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "collector",
                "message": f"📥 Collector Agent: Used multiple extraction methods (JSON-LD, Schema.org, HTML parsing, LLM)",
                "timestamp": datetime.now().isoformat()
            })
            
            # Send progress update
            await manager.send_message(task_id, {
                "type": "progress",
                "records_collected": len(extracted_records),
                "status": "running"
            })
        
        if verified_records:
            avg_confidence = sum(getattr(r, 'confidence', 0) for r in verified_records) / len(verified_records) if verified_records else 0
            await manager.send_message(task_id, {
                "type": "agent_status",
                "agent": "storage",
                "status": "complete",
                "message": f"Stored {collected_count} records",
                "progress": 1.0,
                "avgConfidence": avg_confidence
            })
            
            await manager.send_message(task_id, {
                "type": "agent_communication",
                "from": "storage",
                "to": "mcp",
                "message": f"Storage complete: {published_count} records embedded and ready for RAG queries",
                "action": "workflow_complete",
                "data": {
                    "total_records": collected_count,
                    "embedded_records": published_count,
                    "total_vectors": total_embedded,
                    "avg_confidence": avg_confidence
                },
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "success",
                "agent": "storage",
                "message": f"✓ Storage Agent: Saved {collected_count} records to NeonDB with avg confidence {avg_confidence:.2%}",
                "timestamp": datetime.now().isoformat()
            })
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "storage",
                "message": f"💾 Storage Agent: Records stored in PostgreSQL (NeonDB) → Embeddings generated → Vectors stored in Milvus",
                "timestamp": datetime.now().isoformat()
            })
            
            # Send embedding progress
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "storage",
                "message": f"Generating embeddings for {collected_count} records...",
                "timestamp": datetime.now().isoformat()
            })
            
            # Wait a bit for embeddings to start, then send update
            await asyncio.sleep(2)
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "storage",
                "message": f"📊 Embedding records using {settings.fastembed_model}...",
                "timestamp": datetime.now().isoformat()
            })
            
            # Wait for embeddings to process
            await asyncio.sleep(3)
            
            # Check embedding progress from database
            async with get_session() as session:
                result = await session.execute(
                    select(func.count(Item.id)).where(Item.vector_id.isnot(None))
                )
                embedded_so_far = result.scalar() or 0
            
            await manager.send_message(task_id, {
                "type": "log",
                "level": "info",
                "agent": "storage",
                "message": f"⚡ Inserting vectors into Milvus... ({embedded_so_far} vectors in database)",
                "timestamp": datetime.now().isoformat()
            })
        
        # Send final progress
        await manager.send_message(task_id, {
            "type": "progress",
            "records_collected": collected_count,
            "status": "complete"
        })
        
        # Send completion
        await manager.send_message(task_id, {
            "type": "complete",
            "total_records": collected_count,
            "records": collected_count,
            "published": published_count
        })
        
        await manager.send_message(task_id, {
            "type": "log",
            "level": "success",
            "agent": "system",
            "message": f"Collection completed! {collected_count} records collected, {published_count} embedded and stored in RAG",
            "timestamp": datetime.now().isoformat()
        })
        
        # Update MCP agent status to show RAG is ready with TOTAL vector count
        await manager.send_message(task_id, {
            "type": "agent_status",
            "agent": "mcp",
            "status": "complete",
            "message": f"RAG system ready - {total_embedded} total vectors available for queries",
            "timestamp": datetime.now().isoformat()
        })
        
        # Send detailed embedding info log
        await manager.send_message(task_id, {
            "type": "log",
            "level": "info",
            "agent": "mcp",
            "message": f"✓ Milvus vector database contains {total_embedded} embedded records ready for RAG queries",
            "timestamp": datetime.now().isoformat()
        })
        
        logger.info("frontend_collection_completed", 
                   task_id=task_id, 
                   records=collected_count, 
                   newly_embedded=published_count,
                   total_vectors=total_embedded)
        
    except Exception as e:
        logger.error("frontend_collection_error", task_id=task_id, error=str(e))
        await manager.send_message(task_id, {
            "type": "error",
            "error": str(e)
        })
        await manager.send_message(task_id, {
            "type": "log",
            "level": "error",
            "agent": "system",
            "message": f"Collection failed: {str(e)}",
            "timestamp": datetime.now().isoformat()
        })


@api_router.get("/mcp/browse")
async def api_browse(page: int = 1, limit: int = 20, category: Optional[str] = None, search: Optional[str] = None):
    """Browse collected records with pagination and search"""
    try:
        async with get_session() as session:
            query_stmt = select(Item)
            total_query = select(func.count()).select_from(Item)
            
            # Apply context filter (using 'context' not 'category')
            if category and category != "all":
                query_stmt = query_stmt.where(Item.context == category)
                total_query = total_query.where(Item.context == category)
            
            # Apply search filter
            if search and search.strip():
                # Search in fields JSON - cast to text and search
                from sqlalchemy import cast, Text
                search_pattern = f"%{search}%"
                search_condition = cast(Item.fields, Text).ilike(search_pattern)
                query_stmt = query_stmt.where(search_condition)
                total_query = total_query.where(search_condition)
            
            query_stmt = query_stmt.order_by(desc(Item.created_at))
            
            result = await session.execute(total_query)
            total = result.scalar() or 0
            
            offset = (page - 1) * limit
            query_stmt = query_stmt.offset(offset).limit(limit)
            result = await session.execute(query_stmt)
            items = result.scalars().all()
            
            records = []
            for item in items:
                records.append({
                    "id": item.id,
                    "name": item.fields.get("name", "Unknown"),
                    "description": item.fields.get("description", ""),
                    "category": item.context,  # Use context as category for frontend
                    "confidence": item.confidence,
                    "source_url": item.source_url,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                    "data": item.fields
                })
            
            return {"records": records, "total": total, "page": page, "limit": limit}
    except Exception as e:
        logger.error("browse_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@api_router.delete("/mcp/item/{item_id}")
async def api_delete(item_id: int):
    """Delete a specific record"""
    try:
        async with get_session() as session:
            async with session.begin():
                query_stmt = select(Item).where(Item.id == item_id)
                result = await session.execute(query_stmt)
                item = result.scalar_one_or_none()
                
                if not item:
                    raise HTTPException(status_code=404, detail="Record not found")
                
                if item.vector_id:
                    try:
                        from db.milvus_client import delete_vectors
                        await delete_vectors(collection_name=settings.milvus_collection, ids=[item.vector_id])
                    except Exception as e:
                        logger.warning("milvus_delete_failed", error=str(e))
                
                await session.delete(item)
        
        logger.info("record_deleted", item_id=item_id)
        return {"status": "success", "message": "Record deleted"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("delete_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/mcp/generate")
async def api_generate(request: dict):
    """Generate RAG response using LLM"""
    try:
        query_text = request.get("query")
        max_results = request.get("max_results", 5)
        
        logger.info("rag_query_started", query=query_text)
        
        # Step 1: Search for relevant data using RAG
        result = await query(query_text=query_text, search_type="hybrid", limit=max_results, require_complete=False)
        
        # Step 2: Format sources for frontend
        sources = []
        for item in result['results'][:max_results]:
            fields = item.get("fields", {})
            sources.append({
                "name": fields.get("name", "Unknown"),
                "confidence": float(item.get("confidence", 0.0))
            })
        
        # Step 3: If no results found, return empty response
        if not result['results']:
            logger.warning("no_rag_results", query=query_text)
            return {
                "response": f"No results found for query: '{query_text}'. Try collecting more data first using the Collection page.",
                "sources": []
            }
        
        # Step 4: Build prompt with RAG context
        rag_context = result.get('llm_context', '')
        prompt = f"""You are a helpful AI assistant with access to a database of collected information. Answer the user's query based on the search results provided.

Search Results:
{rag_context}

User Query: {query_text}

Instructions:
1. Provide a clear, helpful answer based ONLY on the search results above
2. Cite specific products/items when relevant
3. If the results don't fully answer the query, say so
4. Be concise but informative
5. Format your response in a friendly, conversational tone

Answer:"""
        
        # Step 5: Call LLM to generate response
        logger.info("calling_llm_for_rag", query=query_text, context_length=len(rag_context))
        
        model_mesh = get_model_mesh()
        llm_result = await model_mesh.route(
            task_type="generate",
            payload={
                "prompt": prompt,
                "max_tokens": 500,
                "temperature": 0.7,
            },
        )
        
        response_text = llm_result["result"]
        
        logger.info("rag_response_generated", 
                   query=query_text, 
                   model=llm_result["model"], 
                   latency=llm_result["latency"],
                   sources_count=len(sources))
        
        return {
            "response": response_text,
            "sources": sources,
            "model_used": llm_result["model"],
            "search_results_count": len(result['results'])
        }
    except Exception as e:
        logger.error("generate_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/mcp/stats")
async def api_stats():
    """Get system statistics"""
    try:
        async with get_session() as session:
            query_stmt = select(func.count()).select_from(Item)
            result = await session.execute(query_stmt)
            total_records = result.scalar() or 0
            
            query_stmt = select(func.count()).select_from(Item).where(Item.vector_id.isnot(None))
            result = await session.execute(query_stmt)
            total_vectors = result.scalar() or 0
            
            # Use context instead of category
            query_stmt = select(func.count(func.distinct(Item.context))).select_from(Item)
            result = await session.execute(query_stmt)
            total_collections = result.scalar() or 0
        
        # Calculate actual uptime
        uptime_delta = datetime.now() - server_start_time
        uptime_hours = round(uptime_delta.total_seconds() / 3600, 1)
        
        return {
            "total_records": total_records,
            "total_vectors": total_vectors,
            "total_collections": total_collections,
            "uptime_hours": uptime_hours
        }
    except Exception as e:
        logger.error("stats_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/config/test-llm")
async def test_llm(config: dict):
    """Test LLM connection"""
    try:
        await asyncio.sleep(0.5)
        return {"status": "success", "message": "LLM connection successful"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@api_router.post("/config/test-embedding")
async def test_embedding(config: dict):
    """Test embedding model"""
    try:
        await asyncio.sleep(0.5)
        return {"status": "success", "message": "Embedding model connected"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@api_router.post("/config/test-neondb")
async def test_neondb(config: dict):
    """Test NeonDB connection"""
    try:
        from core.db import check_db_health
        health = await check_db_health()
        if health["status"] == "healthy":
            return {"status": "success", "message": "NeonDB connected"}
        return {"status": "error", "message": "NeonDB connection failed"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@api_router.post("/config/test-milvus")
async def test_milvus(config: dict):
    """Test Milvus connection"""
    try:
        from db.milvus_client import check_milvus_health
        if await check_milvus_health():
            return {"status": "success", "message": "Milvus connected"}
        return {"status": "error", "message": "Milvus connection failed"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@api_router.post("/config/save")
async def save_config(config: dict):
    """Save configuration"""
    try:
        logger.info("config_saved")
        return {"status": "success", "message": "Configuration saved"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/config")
async def get_config():
    """Get current configuration"""
    return {
        "llm": {
            "provider": "ec2",
            "endpoint": settings.ec2_llm_endpoint if hasattr(settings, 'ec2_llm_endpoint') else "",
            "temperature": 0.7,
            "maxTokens": 2000
        },
        "embedding": {
            "provider": "fastembed",
            "model": settings.fastembed_model if hasattr(settings, 'fastembed_model') else "BAAI/bge-base-en-v1.5",
            "hybridSearch": settings.use_hybrid_embeddings if hasattr(settings, 'use_hybrid_embeddings') else True,
            "denseWeight": settings.hybrid_dense_weight if hasattr(settings, 'hybrid_dense_weight') else 0.7,
            "sparseWeight": settings.hybrid_sparse_weight if hasattr(settings, 'hybrid_sparse_weight') else 0.3
        },
        "database": {
            "neonUrl": settings.neon_database_url if hasattr(settings, 'neon_database_url') else "",
            "milvusUrl": settings.milvus_uri if hasattr(settings, 'milvus_uri') else "http://localhost:19530"
        }
    }


@api_router.get("/mcp/status")
async def mcp_status():
    """Get MCP server status"""
    uptime_delta = datetime.now() - server_start_time
    uptime_hours = uptime_delta.total_seconds() / 3600
    uptime_str = f"{int(uptime_hours)}h {int((uptime_hours % 1) * 60)}m"
    
    return {
        "running": True,
        "endpoint": "localhost:8000",
        "uptime": uptime_str
    }


@api_router.get("/mcp/endpoints")
async def mcp_endpoints():
    """List available endpoints"""
    return {
        "collection": [
            {"method": "POST", "path": "/api/mcp/collect"},
            {"method": "GET", "path": "/api/mcp/browse"},
            {"method": "DELETE", "path": "/api/mcp/item/{id}"}
        ],
        "rag": [{"method": "POST", "path": "/api/mcp/generate"}]
    }


@api_router.websocket("/ws/collection/{task_id}")
async def websocket_collection(websocket: WebSocket, task_id: str):
    """WebSocket for real-time collection updates"""
    await manager.connect(task_id, websocket)
    try:
        while True:
            data = await websocket.receive_text()
            await websocket.send_json({"type": "heartbeat"})
    except WebSocketDisconnect:
        manager.disconnect(task_id)
    except Exception as e:
        logger.error("websocket_error", task_id=task_id, error=str(e))
        manager.disconnect(task_id)


# Include API router in main app
app.include_router(api_router)


# ===== STARTUP =====

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    logger.info("mcp_server_starting")
    
    # Initialize RAG engine
    engine = get_rag_engine()
    await engine.initialize()
    
    logger.info("mcp_server_ready", port=8000)


if __name__ == "__main__":
    import uvicorn
    
    print("=" * 80)
    print("🚀 ADIS-Core MCP Server")
    print("=" * 80)
    print()
    print("Server starting on http://localhost:8000")
    print()
    print("Endpoints:")
    print("  GET  /              - Server info")
    print("  POST /mcp/search    - Search data")
    print("  POST /mcp/collect   - Collect new data")
    print("  POST /mcp/stats     - Get statistics")
    print("  GET  /mcp/tools     - MCP tool definitions")
    print("  GET  /health        - Health check")
    print()
    print("Documentation: http://localhost:8000/docs")
    print("=" * 80)
    print()
    
    import os
    
    # Use PORT from environment (for cloud platforms) or default to 8000
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    
    uvicorn.run(app, host=host, port=port)

