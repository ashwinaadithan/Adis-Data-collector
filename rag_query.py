"""
RAG Query System - Semantic Search over your collected data
"""
import asyncio
from typing import List, Dict, Any, Optional
from sqlalchemy import select
from core.db import get_session
from db.models import Item
from db.milvus_client import MilvusClient
from pymilvus import connections, Collection
from core.hybrid_embedder import get_hybrid_embedder
from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class RAGQueryEngine:
    """
    Semantic search engine for querying collected data
    
    Features:
    - Semantic search (find similar meaning, not just keywords)
    - Hybrid search (dense + sparse vectors)
    - Filtering by confidence, category, date
    - Context window building for LLMs
    """
    
    def __init__(self):
        self.embedder = None
        self.milvus_connected = False
        
    async def initialize(self):
        """Initialize embedder and Milvus connection"""
        if not self.milvus_connected:
            connections.connect(
                alias="default",
                uri=settings.milvus_uri,
                token=settings.milvus_token,
            )
            self.milvus_connected = True
            logger.info("rag_engine_initialized")
        
        if not self.embedder:
            self.embedder = get_hybrid_embedder()
            logger.info("embedder_initialized")
    
    async def semantic_search(
        self,
        query: str,
        limit: int = 10,
        min_confidence: float = 0.5,
        category_filter: Optional[str] = None,
        require_complete: bool = True,  # NEW: Only complete products
    ) -> List[Dict[str, Any]]:
        """
        Semantic search: Find records similar in MEANING to the query
        
        Example:
            query = "cheap laptop for students"
            → Finds: laptops under 40k, budget laptops, student laptops
        
        Args:
            query: Natural language query
            limit: Max results to return
            min_confidence: Minimum confidence score (0.0-1.0)
            category_filter: "laptops", "anime", etc.
            require_complete: Only return records with price AND specs
        
        Returns:
            List of matching records with metadata
        """
        await self.initialize()
        
        logger.info("semantic_search", query=query, limit=limit)
        
        # Step 1: Generate query embedding
        query_embedding = await self.embedder.embed_query(query)
        
        # Step 2: Search Milvus for similar vectors (get more, will filter)
        collection = Collection(settings.milvus_collection)
        collection.load()
        
        # Build filter expression
        filter_expr = f"confidence >= {min_confidence}"
        
        # Search parameters
        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": 10},
        }
        
        # Perform vector search (get more results since we'll filter)
        search_limit = limit * 5 if require_complete else limit * 2
        results = collection.search(
            data=[query_embedding.dense_vector],
            anns_field="vector",
            param=search_params,
            limit=search_limit,  # Get extra for filtering
            expr=filter_expr,
            output_fields=["neon_id", "confidence", "data_hash"],
        )
        
        # Step 3: Fetch full records from NeonDB
        if not results or len(results[0]) == 0:
            logger.warning("no_results_found", query=query)
            return []
        
        neon_ids = [hit.entity.get("neon_id") for hit in results[0]]
        scores = [hit.score for hit in results[0]]
        
        # Build SQL query with optional price/specs filter
        async with get_session() as session:
            async with session.begin():
                from sqlalchemy import and_
                
                query_filters = [Item.id.in_(neon_ids)]
                
                # CRITICAL FIX: Only get records with price AND specs
                if require_complete:
                    query_filters.append(Item.fields['price'].astext != 'null')
                    query_filters.append(Item.fields['price'].astext != '')
                    query_filters.append(Item.fields['specs'].astext != 'null')
                    query_filters.append(Item.fields['specs'].astext != '')
                
                result = await session.execute(
                    select(Item).where(and_(*query_filters))
                )
                items = {item.id: item for item in result.scalars().all()}
        
        # Step 4: Build response with scores
        matched_records = []
        for neon_id, score in zip(neon_ids, scores):
            if neon_id not in items:
                continue
            
            item = items[neon_id]
            
            # Apply category filter
            if category_filter:
                name = item.fields.get('name', '').lower()
                description = item.fields.get('description', '').lower()
                text = name + " " + description
                
                if category_filter.lower() not in text:
                    continue
            
            # Boost score if record has complete data (price + specs)
            has_price = bool(item.fields.get('price'))
            has_specs = bool(item.fields.get('specs'))
            completeness_boost = 1.0
            
            if has_price and has_specs:
                completeness_boost = 1.2  # 20% boost for complete products
            elif has_price or has_specs:
                completeness_boost = 1.1  # 10% boost for partial data
            
            boosted_score = float(score) * completeness_boost
            
            matched_records.append({
                "id": item.id,
                "fields": item.fields,
                "confidence": item.confidence,
                "similarity_score": boosted_score,
                "created_at": item.created_at.isoformat(),
                "vector_id": item.vector_id,
            })
        
        # Sort by boosted similarity score (complete products rank higher)
        matched_records.sort(key=lambda x: x['similarity_score'], reverse=True)
        
        # Return top N
        matched_records = matched_records[:limit]
        
        logger.info("search_complete", results=len(matched_records))
        return matched_records
    
    async def keyword_search(
        self,
        keywords: str,
        limit: int = 10,
        category_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Keyword search: Exact text matching (SQL LIKE)
        
        Example:
            keywords = "ryzen 5"
            → Finds: Records containing "ryzen 5" in any field
        
        Args:
            keywords: Keywords to search for
            limit: Max results to return
            category_filter: Optional category filter
        
        Returns:
            List of matching records
        """
        logger.info("keyword_search", keywords=keywords)
        
        async with get_session() as session:
            async with session.begin():
                from sqlalchemy import cast, String, or_
                
                # Search in JSONB fields (convert to text for search)
                query = select(Item).where(
                    or_(
                        cast(Item.fields['name'], String).ilike(f'%{keywords}%'),
                        cast(Item.fields['description'], String).ilike(f'%{keywords}%'),
                        cast(Item.fields['specs'], String).ilike(f'%{keywords}%'),
                    )
                ).order_by(Item.confidence.desc()).limit(limit)
                
                result = await session.execute(query)
                items = result.scalars().all()
                
                matched_records = []
                for item in items:
                    # Apply category filter
                    if category_filter:
                        name = item.fields.get('name', '').lower()
                        description = item.fields.get('description', '').lower()
                        text = name + " " + description
                        
                        if category_filter.lower() not in text:
                            continue
                    
                    matched_records.append({
                        "id": item.id,
                        "fields": item.fields,
                        "confidence": item.confidence,
                        "created_at": item.created_at.isoformat(),
                        "vector_id": item.vector_id,
                    })
        
        logger.info("keyword_search_complete", results=len(matched_records))
        return matched_records
    
    async def hybrid_search(
        self,
        query: str,
        limit: int = 10,
        semantic_weight: float = 0.7,
        keyword_weight: float = 0.3,
        category_filter: Optional[str] = None,
        require_complete: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid search: Combine semantic + keyword search
        
        Best of both worlds:
        - Semantic: Understands meaning
        - Keyword: Exact matches
        
        Args:
            query: Search query
            limit: Max results
            semantic_weight: Weight for semantic results (0-1)
            keyword_weight: Weight for keyword results (0-1)
            category_filter: Optional category
            require_complete: Only complete products
        
        Returns:
            Combined and re-ranked results
        """
        logger.info("hybrid_search", query=query)
        
        # Get both result sets
        semantic_results = await self.semantic_search(
            query, limit=limit * 2, category_filter=category_filter, require_complete=require_complete
        )
        keyword_results = await self.keyword_search(
            query, limit=limit * 2, category_filter=category_filter
        )
        
        # Combine and score
        combined_scores = {}
        
        # Add semantic scores
        for i, result in enumerate(semantic_results):
            result_id = result['id']
            # Rank score (higher rank = higher score)
            rank_score = 1.0 - (i / len(semantic_results))
            similarity_score = result.get('similarity_score', 0.5)
            combined_scores[result_id] = {
                'result': result,
                'score': semantic_weight * (rank_score * 0.5 + similarity_score * 0.5)
            }
        
        # Add keyword scores
        for i, result in enumerate(keyword_results):
            result_id = result['id']
            rank_score = 1.0 - (i / len(keyword_results))
            
            if result_id in combined_scores:
                # Boost if found in both
                combined_scores[result_id]['score'] += keyword_weight * rank_score
            else:
                combined_scores[result_id] = {
                    'result': result,
                    'score': keyword_weight * rank_score
                }
        
        # Sort by combined score
        sorted_results = sorted(
            combined_scores.values(),
            key=lambda x: x['score'],
            reverse=True
        )[:limit]
        
        # Return results with hybrid scores
        final_results = []
        for item in sorted_results:
            result = item['result']
            result['hybrid_score'] = item['score']
            final_results.append(result)
        
        logger.info("hybrid_search_complete", results=len(final_results))
        return final_results
    
    def format_for_llm(
        self,
        results: List[Dict[str, Any]],
        query: str,
        max_context_length: int = 4000,
    ) -> str:
        """
        Format search results for LLM context
        
        Creates a structured context window that LLMs can understand
        
        Args:
            results: Search results
            query: Original query
            max_context_length: Max characters for context
        
        Returns:
            Formatted string for LLM prompt
        """
        if not results:
            return f"No results found for query: '{query}'"
        
        context_parts = [
            f"# Search Results for: '{query}'",
            f"Found {len(results)} relevant records:",
            ""
        ]
        
        for i, result in enumerate(results, 1):
            fields = result['fields']
            confidence = result.get('confidence', 0)
            
            context_parts.append(f"## Result {i} (Confidence: {confidence:.2f})")
            
            # Add available fields
            if 'name' in fields:
                context_parts.append(f"**Name:** {fields['name']}")
            
            if 'price' in fields:
                context_parts.append(f"**Price:** ₹{fields['price']:,.2f}")
            
            if 'specs' in fields:
                specs = fields['specs']
                if len(specs) > 200:
                    specs = specs[:200] + "..."
                context_parts.append(f"**Specs:** {specs}")
            
            if 'description' in fields:
                desc = fields['description']
                if len(desc) > 300:
                    desc = desc[:300] + "..."
                context_parts.append(f"**Description:** {desc}")
            
            if 'rating' in fields:
                context_parts.append(f"**Rating:** {fields['rating']}/10")
            
            # Add metadata
            if 'similarity_score' in result:
                context_parts.append(f"*Relevance: {result['similarity_score']:.2f}*")
            
            context_parts.append("")  # Blank line between results
            
            # Check length
            current_length = len('\n'.join(context_parts))
            if current_length > max_context_length:
                context_parts.append("... (more results truncated)")
                break
        
        return '\n'.join(context_parts)
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get RAG system statistics"""
        async with get_session() as session:
            async with session.begin():
                from sqlalchemy import func
                
                result = await session.execute(
                    select(
                        func.count(Item.id).label('total'),
                        func.count(Item.vector_id).filter(Item.vector_id.isnot(None)).label('embedded'),
                        func.avg(Item.confidence).label('avg_confidence'),
                    )
                )
                stats = result.first()
                
                return {
                    "total_records": stats.total,
                    "embedded_records": stats.embedded,
                    "embedding_coverage": f"{(stats.embedded / stats.total * 100):.1f}%" if stats.total > 0 else "0%",
                    "avg_confidence": round(stats.avg_confidence, 2) if stats.avg_confidence else 0,
                    "milvus_collection": settings.milvus_collection,
                    "embedding_model": settings.fastembed_model,
                    "embedding_dimension": settings.embedding_dimension,
                }


# Singleton instance
_rag_engine = None

def get_rag_engine() -> RAGQueryEngine:
    """Get or create RAG engine singleton"""
    global _rag_engine
    if _rag_engine is None:
        _rag_engine = RAGQueryEngine()
    return _rag_engine


async def query(
    query_text: str,
    search_type: str = "hybrid",  # "semantic", "keyword", or "hybrid"
    limit: int = 5,
    category: Optional[str] = None,
    require_complete: bool = True,  # NEW: Only complete products by default
) -> Dict[str, Any]:
    """
    Main query function - Use this for LLM integration
    
    Args:
        query_text: User's natural language query
        search_type: "semantic" (meaning), "keyword" (exact), "hybrid" (both)
        limit: Max results
        category: Optional filter ("laptops", "anime", etc.)
        require_complete: Only return records with price AND specs (default: True)
    
    Returns:
        {
            "query": original query,
            "results": list of matches,
            "llm_context": formatted string for LLM,
            "stats": search metadata
        }
    """
    engine = get_rag_engine()
    
    # Perform search based on type
    if search_type == "semantic":
        results = await engine.semantic_search(
            query_text, limit, category_filter=category, require_complete=require_complete
        )
    elif search_type == "keyword":
        results = await engine.keyword_search(query_text, limit, category_filter=category)
    else:  # hybrid
        results = await engine.hybrid_search(
            query_text, limit, category_filter=category, require_complete=require_complete
        )
    
    # Format for LLM
    llm_context = engine.format_for_llm(results, query_text)
    
    return {
        "query": query_text,
        "search_type": search_type,
        "category_filter": category,
        "results": results,
        "llm_context": llm_context,
        "count": len(results),
        "stats": await engine.get_stats(),
    }


# CLI interface
async def main():
    """Interactive query interface"""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python rag_query.py <query> [semantic|keyword|hybrid] [limit] [category]")
        print()
        print("Examples:")
        print("  python rag_query.py 'best laptop for students'")
        print("  python rag_query.py 'ryzen 5 laptop' hybrid 10")
        print("  python rag_query.py 'laptop under 40000' semantic 5 laptops")
        return
    
    query_text = sys.argv[1]
    search_type = sys.argv[2] if len(sys.argv) > 2 else "hybrid"
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    category = sys.argv[4] if len(sys.argv) > 4 else None
    
    print("=" * 80)
    print("🔍 RAG QUERY SYSTEM")
    print("=" * 80)
    print()
    print(f"Query: {query_text}")
    print(f"Search Type: {search_type}")
    print(f"Limit: {limit}")
    if category:
        print(f"Category: {category}")
    print()
    print("Searching...")
    print()
    
    result = await query(query_text, search_type, limit, category)
    
    print("─" * 80)
    print(f"📊 Found {result['count']} results")
    print("─" * 80)
    print()
    
    for i, item in enumerate(result['results'], 1):
        fields = item['fields']
        print(f"Result {i}:")
        
        if 'name' in fields:
            print(f"  Name: {fields['name']}")
        if 'price' in fields:
            print(f"  Price: ₹{fields['price']:,.2f}")
        if 'specs' in fields:
            specs = fields['specs']
            if len(specs) > 100:
                specs = specs[:100] + "..."
            print(f"  Specs: {specs}")
        
        print(f"  Confidence: {item['confidence']:.2f}")
        
        if 'similarity_score' in item:
            print(f"  Similarity: {item['similarity_score']:.2f}")
        if 'hybrid_score' in item:
            print(f"  Hybrid Score: {item['hybrid_score']:.2f}")
        
        print()
    
    print("=" * 80)
    print("📋 LLM CONTEXT (formatted for prompts)")
    print("=" * 80)
    print()
    print(result['llm_context'])
    print()
    
    print("=" * 80)
    print("📊 RAG SYSTEM STATS")
    print("=" * 80)
    for key, value in result['stats'].items():
        print(f"  {key}: {value}")
    print()


if __name__ == "__main__":
    asyncio.run(main())

