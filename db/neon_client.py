"""
NeonDB helper functions for CRUD operations
All functions use async context managers
"""
from typing import Any, Dict, List, Optional
from datetime import datetime
from sqlalchemy import select, update, and_
from sqlalchemy.dialects.postgresql import insert
from core.db import get_session
from db.models import Source, Item, Provenance, Trace, Session
from graph.state import AgentState, CandidateSource
from utils.logger import get_logger

logger = get_logger(__name__)


async def save_sources(
    task_id: str,
    sources: List[CandidateSource],
) -> List[int]:
    """Save discovered sources to database"""
    
    if not sources:
        return []
    
    source_ids = []
    
    async with get_session() as session:
        async with session.begin():
            for source in sources:
                db_source = Source(
                    task_id=task_id,
                    name=source.name,
                    url=source.url,
                    source_type=source.source_type,
                    trust_score=source.trust_score,
                    probe_status=source.probe_status,
                    probe_headers=source.probe_headers,
                    has_json_ld=source.has_json_ld,
                    has_schema_org=source.has_schema_org,
                    meta_data=source.metadata,
                    discovered_at=source.discovered_at,
                )
                session.add(db_source)
                await session.flush()
                source_ids.append(db_source.id)
    
    logger.info("sources_saved", count=len(source_ids))
    return source_ids


async def save_items(item_data_list: List[Dict[str, Any]]) -> List[int]:
    """Batch insert items to NeonDB"""
    
    if not item_data_list:
        return []
    
    item_ids = []
    
    async with get_session() as session:
        async with session.begin():
            for item_data in item_data_list:
                db_item = Item(**item_data)
                session.add(db_item)
                await session.flush()
                item_ids.append(db_item.id)
    
    logger.info("items_saved", count=len(item_ids))
    return item_ids


async def update_item_vector_id(item_id: int, vector_id: str):
    """Update item with Milvus vector ID"""
    
    async with get_session() as session:
        async with session.begin():
            stmt = (
                update(Item)
                .where(Item.id == item_id)
                .values(vector_id=vector_id)
            )
            await session.execute(stmt)
    
    logger.debug("item_vector_updated", item_id=item_id, vector_id=vector_id)


async def save_trace(state: AgentState):
    """Save or update execution trace"""
    
    async with get_session() as session:
        async with session.begin():
            stmt = insert(Trace).values(
                task_id=state.task_id,
                trace_id=str(state.task_id),
                intent=state.intent.dict(),
                agent_trace=state.agent_trace,
                status=state.status,
                errors=state.errors,
                warnings=state.warnings,
                updated_at=datetime.utcnow(),
            )
            
            # On conflict, update
            stmt = stmt.on_conflict_do_update(
                index_elements=["task_id"],
                set_={
                    "agent_trace": stmt.excluded.agent_trace,
                    "status": stmt.excluded.status,
                    "errors": stmt.excluded.errors,
                    "warnings": stmt.excluded.warnings,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            
            await session.execute(stmt)
    
    logger.debug("trace_saved", task_id=state.task_id)


async def get_trace(task_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve execution trace"""
    
    async with get_session() as session:
        stmt = select(Trace).where(Trace.task_id == task_id)
        result = await session.execute(stmt)
        trace = result.scalar_one_or_none()
        
        if trace:
            return {
                "task_id": trace.task_id,
                "trace_id": trace.trace_id,
                "intent": trace.intent,
                "agent_trace": trace.agent_trace,
                "status": trace.status,
                "errors": trace.errors,
                "warnings": trace.warnings,
                "created_at": trace.created_at,
                "updated_at": trace.updated_at,
            }
        
        return None


async def search_items(item_ids: List[int]) -> List[Dict[str, Any]]:
    """Search items by IDs"""
    
    async with get_session() as session:
        stmt = select(Item).where(Item.id.in_(item_ids))
        result = await session.execute(stmt)
        items = result.scalars().all()
        
        return [
            {
                "id": item.id,
                "context": item.context,
                "fields": item.fields,
                "source_url": item.source_url,
                "source_name": item.source_name,
                "data_hash": item.data_hash,
                "confidence": item.confidence,
                "scraped_at": item.scraped_at,
            }
            for item in items
        ]


async def get_sources_by_context(context: str) -> List[Dict[str, Any]]:
    """Get sources for a context"""
    
    async with get_session() as session:
        stmt = (
            select(Source)
            .where(Source.meta_data["context"].astext == context)
            .order_by(Source.trust_score.desc())
        )
        result = await session.execute(stmt)
        sources = result.scalars().all()
        
        return [
            {
                "name": source.name,
                "url": source.url,
                "trust_score": source.trust_score,
                "source_type": source.source_type,
            }
            for source in sources
        ]


async def get_context_stats() -> List[Dict[str, Any]]:
    """Get statistics by context"""
    
    async with get_session() as session:
        from sqlalchemy import func
        
        stmt = (
            select(
                Item.context,
                func.count(Item.id).label("count"),
                func.avg(Item.confidence).label("avg_confidence"),
            )
            .where(Item.published == True)
            .group_by(Item.context)
        )
        
        result = await session.execute(stmt)
        rows = result.all()
        
        return [
            {
                "context": row.context,
                "count": row.count,
                "avg_confidence": float(row.avg_confidence) if row.avg_confidence else 0.0,
            }
            for row in rows
        ]


# ===== SESSION MANAGEMENT =====

async def create_session(title: str) -> str:
    """Create a new session"""
    import uuid
    session_id = str(uuid.uuid4())
    
    async with get_session() as session:
        async with session.begin():
            db_session = Session(
                id=session_id,
                title=title,
            )
            session.add(db_session)
    
    logger.info("session_created", session_id=session_id, title=title)
    return session_id


async def get_sessions(limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
    """Get recent sessions"""
    async with get_session() as session:
        stmt = (
            select(Session)
            .order_by(Session.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await session.execute(stmt)
        sessions = result.scalars().all()
        
        return [
            {
                "id": s.id,
                "title": s.title,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in sessions
        ]


async def get_session_items(session_id: str) -> List[Dict[str, Any]]:
    """Get all items for a session"""
    async with get_session() as session:
        try:
            stmt = (
                select(Item)
                .where(Item.session_id == session_id)
                .order_by(Item.created_at.desc())
            )
            result = await session.execute(stmt)
            items = result.scalars().all()
            
            return [
                {
                    "id": item.id,
                    "context": item.context,
                    "fields": item.fields,
                    "source_url": item.source_url,
                    "source_name": item.source_name,
                    "confidence": item.confidence,
                    "scraped_at": item.scraped_at.isoformat() if item.scraped_at else None,
                }
                for item in items
            ]
        except Exception as e:
            error_str = str(e)
            # Check if error is about missing column
            if "session_id" in error_str and ("does not exist" in error_str or "UndefinedColumnError" in error_str):
                logger.warning("session_id_column_missing", table="items", error=error_str)
                # Return empty list if column doesn't exist yet
                return []
            # Re-raise other errors
            raise