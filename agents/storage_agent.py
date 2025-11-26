"""
StorageAgent: Validates, scores, and persists data to Neon + Milvus
"""
import asyncio
from typing import Any, Dict, List
from datetime import datetime
from core.agent_base import BaseAgent
from graph.state import AgentState, ExtractedRecord, VerifiedRecord
from config.settings import get_settings
from utils.logger import get_logger
from db.neon_client import save_items, update_item_vector_id
from db.milvus_client import insert_vectors, MilvusClient
from core.model_mesh import get_model_mesh

logger = get_logger(__name__)
settings = get_settings()


class StorageAgent(BaseAgent):
    """
    Validates and persists data with two-phase commit:
    1. Insert to NeonDB
    2. Generate embeddings
    3. Insert to Milvus
    4. Update NeonDB with vector_id
    """
    
    def __init__(self):
        super().__init__("StorageAgent")
        self.model_mesh = get_model_mesh()
        self.milvus_client = MilvusClient()
    
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """Plan storage strategy"""
        
        records = state.extracted_records
        
        return {
            "reasoning": f"Validate and store {len(records)} records",
            "record_count": len(records),
        }
    
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """Execute validation and storage"""
        
        records = state.extracted_records
        
        # Filter records: must have at least some required fields
        required_fields = state.intent.required_fields
        valid_records = []
        
        # Track field statistics for debugging
        field_stats = {field: 0 for field in required_fields} if required_fields else {}
        
        for record in records:
            # Quality check: ensure record has meaningful data
            if not record.fields:
                continue
            
            # If required fields specified, check field presence
            if required_fields:
                present_fields = [f for f in required_fields if f in record.fields and record.fields[f]]
                
                # Track which fields are found
                for field in present_fields:
                    field_stats[field] += 1
                
                # Skip records with no required fields at all
                if len(present_fields) == 0:
                    continue
                
                # Store present field count for later adaptive filtering
                record._present_field_count = len(present_fields)
            
            valid_records.append(record)
        
        # Log field statistics
        if required_fields and records:
            logger.info(
                "field_extraction_stats",
                total_records=len(records),
                field_coverage={
                    field: f"{count}/{len(records)} ({100*count//len(records)}%)"
                    for field, count in field_stats.items()
                },
            )
        
        # ADAPTIVE FILTERING: If overall extraction rate is low, be more lenient
        # Calculate average field coverage
        if required_fields and records:
            avg_coverage = sum(field_stats.values()) / (len(field_stats) * len(records))
            
            # If average coverage < 50%, apply lenient filter (accept records with >=1 field)
            # If average coverage >= 50%, apply standard filter (accept records with >=33% fields)
            if avg_coverage < 0.5:
                min_fields_required = 1  # Very lenient
                logger.info(
                    "adaptive_filter_applied",
                    avg_coverage=f"{avg_coverage:.2%}",
                    min_fields_required=min_fields_required,
                    reason="Low overall extraction rate - accepting records with any required field",
                )
            else:
                min_fields_required = max(1, int(len(required_fields) * 0.33))  # 33% threshold
                logger.info(
                    "adaptive_filter_applied",
                    avg_coverage=f"{avg_coverage:.2%}",
                    min_fields_required=min_fields_required,
                    reason="Normal extraction rate - requiring 33% of fields",
                )
            
            # Apply filter
            filtered_records = []
            for record in valid_records:
                present_count = getattr(record, '_present_field_count', 0)
                if present_count >= min_fields_required:
                    filtered_records.append(record)
                else:
                    logger.debug(
                        "record_filtered_adaptive",
                        record_hash=record.data_hash[:8],
                        present_count=present_count,
                        min_required=min_fields_required,
                    )
            
            valid_records = filtered_records
        
        logger.info(
            "records_filtered",
            total=len(records),
            valid=len(valid_records),
            filtered_out=len(records) - len(valid_records),
        )
        
        # Compute confidence scores
        verified_records = []
        for record in valid_records:
            verified = await self._compute_confidence(state, record)
            if verified:
                verified_records.append(verified)
        
        # Persist to databases (batch operation)
        persisted_records = await self._persist_records(state, verified_records)
        
        return {"verified_records": persisted_records}
    
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """Observe storage results"""
        
        verified = action_result["verified_records"]
        
        # Categorize by publish status
        published = [v for v in verified if v.publish_to_rag]
        needs_review = [v for v in verified if v.needs_review]
        archived = [v for v in verified if not v.publish_to_rag and not v.needs_review]
        
        return {
            "verified_records": verified,
            "total": len(verified),
            "published": len(published),
            "needs_review": len(needs_review),
            "archived": len(archived),
        }
    
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate storage results"""
        
        verified = observation["verified_records"]
        
        # Update state
        state.verified_records = verified
        
        if not verified:
            state.add_error("No records persisted")
            return {"complete": True, "status": "storage_failed"}
        
        logger.info(
            "storage_complete",
            total=observation["total"],
            published=observation["published"],
            needs_review=observation["needs_review"],
            archived=observation["archived"],
        )
        
        return {
            "complete": True,
            "status": "success",
            "record_count": len(verified),
        }
    
    async def _compute_confidence(
        self,
        state: AgentState,
        record: ExtractedRecord,
    ) -> VerifiedRecord | None:
        """
        Compute confidence score using improved formula:
        confidence = min(1.0, field_completeness*0.4 + source_trust*0.3 + consensus*0.2 + extraction_quality*0.1)
        """
        
        # 1. Field Completeness Score (40%): Check if required fields are present
        required_fields = state.intent.required_fields
        if required_fields:
            present_fields = [f for f in required_fields if f in record.fields and record.fields[f]]
            field_completeness = len(present_fields) / len(required_fields)
        else:
            # If no required fields, check if record has meaningful data
            field_completeness = 1.0 if record.fields else 0.0
        
        # 2. Source Trust Score (30%): Trust score of the source
        source_trust_scores = [
            s.source.trust_score
            for s in state.filtered_sources
            if s.source.url == record.source_url
        ]
        source_trust = sum(source_trust_scores) / len(source_trust_scores) if source_trust_scores else settings.default_source_trust
        
        # 3. Consensus Score (20%): How many sources agree (same data_hash)
        matching_records = [
            r for r in state.extracted_records
            if r.data_hash == record.data_hash
        ]
        agreeing_sources = len(set(r.source_url for r in matching_records))
        # Normalize: 1 source = 0.5, 2+ sources = 1.0
        consensus_score = min(1.0, 0.5 + (agreeing_sources - 1) * 0.5) if agreeing_sources > 0 else 0.5
        
        # 4. Extraction Quality Score (10%): Based on extraction method
        extraction_quality_map = {
            "api": 1.0,
            "json_ld": 0.95,
            "schema_org": 0.9,
            "llm_extraction": 0.85,
            "html_table": 0.75,
            "html_cards": 0.7,
            "html_list": 0.65,
            "playwright": 0.6,
            "html_static": 0.5,
        }
        extraction_quality = extraction_quality_map.get(record.extraction_method, 0.5)
        
        # Final confidence (weighted sum)
        confidence = min(
            1.0,
            field_completeness * 0.4 +
            source_trust * 0.3 +
            consensus_score * 0.2 +
            extraction_quality * 0.1
        )
        
        # Ensure minimum confidence for records with required fields
        if required_fields and len(present_fields) >= len(required_fields) * 0.7:  # At least 70% fields
            confidence = max(confidence, 0.6)  # Minimum 0.6 if most fields present
        
        # Determine publish status
        publish_to_rag = confidence >= settings.confidence_threshold_publish
        needs_review = (
            confidence >= settings.confidence_threshold_review
            and confidence < settings.confidence_threshold_publish
        )
        
        return VerifiedRecord(
            record=record,
            confidence=confidence,
            consensus_score=consensus_score,
            trust_weight=source_trust,
            verifier_bonus=0.0,
            supporting_sources=[r.source_url for r in matching_records],
            needs_review=needs_review,
            publish_to_rag=publish_to_rag,
        )
    
    async def _deduplicate_records(
        self,
        records: List[VerifiedRecord],
    ) -> List[VerifiedRecord]:
        """
        SMART DEDUPLICATION: Keep best version of each unique item
        
        Strategy:
        1. Group by name similarity (fuzzy matching)
        2. For each group, keep the record with:
           - Highest confidence
           - Most complete fields
           - Best description
        """
        from difflib import SequenceMatcher
        
        if not records:
            return []
        
        # Group records by similar names
        groups = []
        used = set()
        
        for i, rec1 in enumerate(records):
            if i in used:
                continue
            
            # Get name for comparison
            name1 = str(rec1.record.fields.get('name', '')).strip().lower()
            if not name1 or len(name1) < 3:
                continue  # Skip records without meaningful names
            
            # Start a new group
            group = [rec1]
            used.add(i)
            
            # Find similar records
            for j, rec2 in enumerate(records[i+1:], start=i+1):
                if j in used:
                    continue
                
                name2 = str(rec2.record.fields.get('name', '')).strip().lower()
                if not name2 or len(name2) < 3:
                    continue
                
                # Calculate similarity (0.0 to 1.0)
                similarity = SequenceMatcher(None, name1, name2).ratio()
                
                # Consider duplicates if similarity > 85%
                if similarity > 0.85:
                    group.append(rec2)
                    used.add(j)
            
            groups.append(group)
        
        # For each group, pick the best record
        deduplicated = []
        
        for group in groups:
            if len(group) == 1:
                deduplicated.append(group[0])
                continue
            
            # Score each record in the group
            best_record = None
            best_score = -1
            
            for record in group:
                # Calculate quality score
                score = 0.0
                
                # 1. Confidence (40%)
                score += record.confidence * 0.4
                
                # 2. Field completeness (30%)
                field_count = len([v for v in record.record.fields.values() if v and str(v).strip()])
                field_score = min(1.0, field_count / 5)  # Normalize to 5 fields
                score += field_score * 0.3
                
                # 3. Description quality (20%)
                desc = str(record.record.fields.get('description', ''))
                desc_score = min(1.0, len(desc) / 200)  # Good if 200+ chars
                score += desc_score * 0.2
                
                # 4. Rating/data freshness (10%)
                rating = record.record.fields.get('rating', 0)
                if rating:
                    try:
                        rating_score = min(1.0, float(rating) / 10)
                        score += rating_score * 0.1
                    except:
                        pass
                
                # Keep best
                if score > best_score:
                    best_score = score
                    best_record = record
            
            if best_record:
                deduplicated.append(best_record)
                
                # Log deduplication
                if len(group) > 1:
                    logger.debug(
                        "duplicate_group_resolved",
                        name=best_record.record.fields.get('name', '')[:50],
                        duplicates=len(group),
                        kept_confidence=best_record.confidence,
                    )
        
        return deduplicated
    
    async def _persist_records(
        self,
        state: AgentState,
        verified_records: List[VerifiedRecord],
    ) -> List[VerifiedRecord]:
        """
        Two-phase persist with DEDUPLICATION:
        1. Deduplicate by name similarity
        2. Batch insert to NeonDB
        3. Generate embeddings
        4. Insert to Milvus
        """
        
        if not verified_records:
            return []
        
        # PHASE 0: DEDUPLICATE - Keep best version of each item
        deduplicated = await self._deduplicate_records(verified_records)
        
        if not deduplicated:
            logger.warning("all_records_filtered_by_deduplication")
            return []
        
        logger.info(
            "deduplication_complete",
            original=len(verified_records),
            deduplicated=len(deduplicated),
            removed=len(verified_records) - len(deduplicated)
        )
        
        persisted = []
        
        # Phase 1: Batch insert to NeonDB
        try:
            item_data_list = [
            {
                "task_id": state.task_id,
                "session_id": getattr(state, "session_id", None),
                "context": state.intent.context,
                "fields": verified.record.fields,
                "source_url": verified.record.source_url,
                "source_name": verified.record.source_name,
                "data_hash": verified.record.data_hash,
                "confidence": verified.confidence,
                "consensus_score": verified.consensus_score,
                "trust_weight": verified.trust_weight,
                "needs_review": verified.needs_review,
                "published": verified.publish_to_rag,
                "extraction_method": verified.record.extraction_method,
                "scraped_at": verified.record.scraped_at,
            }
            for verified in deduplicated
        ]
            
            neon_ids = await save_items(item_data_list)
            
            # Map neon_ids to verified records
            for i, verified in enumerate(deduplicated): # Changed from verified_records to deduplicated
                if i < len(neon_ids):
                    verified.neon_id = neon_ids[i]
                    persisted.append(verified)
                else:
                    logger.warning("neon_id_mismatch", index=i, total_ids=len(neon_ids))
            
            logger.info("batch_inserted_to_neon", count=len(persisted))
            
        except Exception as e:
            logger.error("batch_insert_failed", error=str(e))
            state.add_error(f"Failed to batch insert records: {e}")
            return []
        
        # Phase 2: Generate embeddings and insert to Milvus (for records with confidence >= 0.5)
        records_to_embed = [
            v for v in persisted
            if v.confidence >= settings.confidence_threshold_review  # Embed records with confidence >= 0.5
        ]
        
        if records_to_embed:
            try:
                # Batch generate embeddings with optimized text formatting
                texts = []
                for verified in records_to_embed:
                    text = self._prepare_embedding_text(verified.record.fields)
                    texts.append(text)
                
                # Check if hybrid embeddings are enabled
                if settings.use_hybrid_embeddings:
                    # Use hybrid embedder (dense + sparse)
                    from core.hybrid_embedder import get_hybrid_embedder
                    
                    hybrid_embedder = get_hybrid_embedder()
                    hybrid_embeddings = await hybrid_embedder.embed_hybrid(texts, update_stats=True)
                    
                    # Extract dense vectors for Milvus
                    embeddings = [h.dense_vector for h in hybrid_embeddings]
                    
                    # Note: Sparse vectors are computed on-the-fly for queries, not stored
                    
                    logger.info(
                        "hybrid_embeddings_generated",
                        count=len(embeddings),
                        dense_dim=len(embeddings[0]) if embeddings else 0,
                        avg_sparse_terms=sum(len(h.sparse_vector) for h in hybrid_embeddings) / len(hybrid_embeddings),
                    )
                else:
                    # Use legacy dense-only embeddings
                    result = await self.model_mesh.route(
                        task_type="embedding",
                        payload={"texts": texts},
                    )
                    embeddings = result["result"]
                
                # Handle different return formats from model_mesh
                # Model mesh returns:
                # - Single text: List[float] (single embedding)
                # - Multiple texts: List[List[float]] (list of embeddings)
                if not isinstance(embeddings, list):
                    # Not a list (shouldn't happen), wrap it
                    embeddings = [embeddings]
                elif len(embeddings) > 0:
                    # Check if first element is a list (batch format)
                    if isinstance(embeddings[0], list):
                        # Already in correct format: List[List[float]]
                        pass
                    else:
                        # Single embedding returned for batch (shouldn't happen), wrap each
                        embeddings = [[e] for e in embeddings]
                else:
                    # Empty list
                    logger.warning("no_embeddings_generated", text_count=len(texts))
                    raise Exception("No embeddings generated from model mesh")
                
                # Batch insert to Milvus
                metadata_list = [
                    {
                        "neon_id": verified.neon_id,
                        "context": state.intent.context,
                        "confidence": verified.confidence,
                        "source_urls": verified.supporting_sources,
                        "data_hash": verified.record.data_hash,
                    }
                    for verified in records_to_embed
                ]
                
                vector_ids = await insert_vectors(
                    collection_name=settings.milvus_collection,
                    vectors=embeddings,
                    metadata=metadata_list,
                )
                
                # Update NeonDB with vector_ids
                for verified, vector_id in zip(records_to_embed, vector_ids):
                    verified.vector_id = vector_id
                    await update_item_vector_id(verified.neon_id, vector_id)
                
                logger.info("batch_embedded_and_stored", count=len(records_to_embed))
                
            except Exception as embedding_error:
                logger.error(
                    "batch_embedding_failed",
                    error=str(embedding_error),
                    count=len(records_to_embed),
                )
                state.add_warning(
                    f"Batch embedding failed: {embedding_error}. "
                    "Records saved to NeonDB but not searchable in vector store."
                )
        
        return persisted
    
    async def _insert_to_neon(
        self,
        state: AgentState,
        verified: VerifiedRecord,
    ) -> int:
        """Insert record to NeonDB (deprecated - use batch insert instead)"""
        # This method is kept for backward compatibility but should use batch insert
        item_data = {
            "task_id": state.task_id,
            "context": state.intent.context,
            "fields": verified.record.fields,
            "source_url": verified.record.source_url,
            "source_name": verified.record.source_name,
            "data_hash": verified.record.data_hash,
            "confidence": verified.confidence,
            "consensus_score": verified.consensus_score,
            "trust_weight": verified.trust_weight,
            "needs_review": verified.needs_review,
            "published": verified.publish_to_rag,
            "extraction_method": verified.record.extraction_method,
            "scraped_at": verified.record.scraped_at,
        }
        
        neon_id = await save_items([item_data])
        return neon_id[0] if neon_id else None
    
    def _prepare_embedding_text(self, fields: Dict[str, Any]) -> str:
        """
        Prepare optimized text for embedding generation
        
        Format strategy:
        - Natural language structure (matches user queries)
        - Field weighting (important fields mentioned multiple times)
        - Semantic context (label + value pairs)
        
        Example output:
        "Lenovo IdeaPad - Intel Core i3, 8GB RAM, 512GB SSD - Price: ₹38990"
        """
        
        # Priority 1: Name/Title (highest weight - repeat for emphasis)
        name = fields.get("name") or fields.get("title") or ""
        text_parts = []
        
        if name:
            text_parts.append(name)  # First mention
        
        # Priority 2: Specs/Features (most important for search)
        specs = fields.get("specs") or fields.get("features") or fields.get("description") or ""
        if specs:
            # Clean up specs (remove excessive whitespace)
            specs_clean = " ".join(str(specs).split())
            if len(specs_clean) > 500:
                specs_clean = specs_clean[:500] + "..."
            text_parts.append(specs_clean)
        
        # Priority 3: Numeric fields (price, rating, etc.)
        numeric_fields = []
        
        price = fields.get("price")
        if price:
            # Format price with currency
            try:
                price_val = float(price)
                numeric_fields.append(f"Price: ₹{price_val:,.0f}")
            except:
                numeric_fields.append(f"Price: {price}")
        
        rating = fields.get("rating")
        if rating:
            try:
                rating_val = float(rating)
                numeric_fields.append(f"Rating: {rating_val}/10")
            except:
                numeric_fields.append(f"Rating: {rating}")
        
        if numeric_fields:
            text_parts.append(" | ".join(numeric_fields))
        
        # Priority 4: Other relevant fields (category, brand, etc.)
        other_fields = []
        for key in ["category", "brand", "manufacturer", "model", "type"]:
            value = fields.get(key)
            if value and key not in ["name", "title", "specs", "features", "description", "price", "rating"]:
                other_fields.append(f"{key.capitalize()}: {value}")
        
        if other_fields:
            text_parts.append(" | ".join(other_fields))
        
        # Join all parts with separators
        # Format: "Name - Specs - Price/Rating | Category/Brand"
        if len(text_parts) == 1:
            embedding_text = text_parts[0]
        elif len(text_parts) == 2:
            embedding_text = f"{text_parts[0]} - {text_parts[1]}"
        else:
            embedding_text = f"{text_parts[0]} - {text_parts[1]} - {' - '.join(text_parts[2:])}"
        
        # Fallback: if no good fields, use all fields
        if not embedding_text or len(embedding_text) < 10:
            all_text = []
            for key, value in fields.items():
                if value:
                    all_text.append(f"{key}: {value}")
            embedding_text = " | ".join(all_text)
        
        # Final cleanup
        embedding_text = " ".join(embedding_text.split())  # Remove excessive whitespace
        
        # Truncate if too long (BGE models work best with <512 tokens)
        if len(embedding_text) > 2000:  # ~400-500 tokens
            embedding_text = embedding_text[:2000] + "..."
        
        return embedding_text