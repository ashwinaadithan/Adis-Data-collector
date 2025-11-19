"""
Milvus client wrapper for vector operations
"""
from typing import Any, Dict, List, Optional
from pymilvus import (
    connections,
    Collection,
    CollectionSchema,
    FieldSchema,
    DataType,
    utility,
)
from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class MilvusClient:
    """Wrapper for Milvus operations"""
    
    def __init__(self):
        self.connected = False
        self._connect()
    
    def _connect(self):
        """Establish connection to Milvus"""
        try:
            connections.connect(
                alias="default",
                uri=settings.milvus_uri,
                token=settings.milvus_token,
            )
            self.connected = True
            logger.info("milvus_connected")
            
            # Ensure collection exists
            self._ensure_collection()
            
        except Exception as e:
            logger.error("milvus_connection_failed", error=str(e))
            self.connected = False
    
    def _ensure_collection(self):
        """Create collection if it doesn't exist"""
        
        if utility.has_collection(settings.milvus_collection):
            logger.info("milvus_collection_exists", name=settings.milvus_collection)
            return
        
        # Define schema
        fields = [
            FieldSchema(
                name="id",
                dtype=DataType.INT64,
                is_primary=True,
                auto_id=True,
            ),
            FieldSchema(
                name="vector",
                dtype=DataType.FLOAT_VECTOR,
                dim=settings.milvus_dimension,
            ),
            FieldSchema(name="neon_id", dtype=DataType.INT64),
            FieldSchema(name="context", dtype=DataType.VARCHAR, max_length=100),
            FieldSchema(name="confidence", dtype=DataType.FLOAT),
            FieldSchema(name="data_hash", dtype=DataType.VARCHAR, max_length=32),
        ]
        
        schema = CollectionSchema(
            fields=fields,
            description="ADIS-Core vector storage",
        )
        
        # Create collection
        collection = Collection(
            name=settings.milvus_collection,
            schema=schema,
        )
        
        # Create index
        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        collection.create_index(
            field_name="vector",
            index_params=index_params,
        )
        
        logger.info("milvus_collection_created", name=settings.milvus_collection)
    
    def get_collection(self) -> Collection:
        """Get collection instance"""
        return Collection(settings.milvus_collection)


async def insert_vectors(
    collection_name: str,
    vectors: List[List[float]],
    metadata: List[Dict[str, Any]],
) -> List[str]:
    """
    Insert vectors into Milvus collection
    
    Args:
        collection_name: Collection name
        vectors: List of vector embeddings
        metadata: List of metadata dicts (neon_id, context, confidence, data_hash)
    
    Returns:
        List of vector IDs
    """
    
    try:
        collection = Collection(collection_name)
        
        # Prepare data
        data = [
            vectors,
            [m["neon_id"] for m in metadata],
            [m["context"] for m in metadata],
            [m["confidence"] for m in metadata],
            [m["data_hash"] for m in metadata],
        ]
        
        # Insert
        result = collection.insert(data)
        
        # Flush to ensure data is persisted
        collection.flush()
        
        logger.info("vectors_inserted", count=len(vectors))
        
        return [str(pk) for pk in result.primary_keys]
        
    except Exception as e:
        logger.error("milvus_insert_failed", error=str(e))
        raise


async def search_vectors(
    collection_name: str,
    query_vectors: List[List[float]],
    limit: int = 10,
    filter_expr: Optional[str] = None,
) -> List[List[Dict[str, Any]]]:
    """
    Search for similar vectors
    
    Args:
        collection_name: Collection name
        query_vectors: Query vector embeddings
        limit: Number of results per query
        filter_expr: Optional filter expression
    
    Returns:
        List of search results (one per query vector)
    """
    
    try:
        collection = Collection(collection_name)
        collection.load()
        
        # Search parameters
        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": 10},
        }
        
        # Execute search
        results = collection.search(
            data=query_vectors,
            anns_field="vector",
            param=search_params,
            limit=limit,
            expr=filter_expr,
            output_fields=["neon_id", "context", "confidence", "data_hash"],
        )
        
        # Format results
        formatted_results = []
        for hits in results:
            hit_list = []
            for hit in hits:
                hit_list.append({
                    "id": hit.id,
                    "distance": hit.distance,
                    "metadata": {
                        "neon_id": hit.entity.get("neon_id"),
                        "context": hit.entity.get("context"),
                        "confidence": hit.entity.get("confidence"),
                        "data_hash": hit.entity.get("data_hash"),
                    },
                })
            formatted_results.append(hit_list)
        
        logger.info("vector_search_complete", query_count=len(query_vectors))
        
        return formatted_results
        
    except Exception as e:
        logger.error("milvus_search_failed", error=str(e))
        raise


async def delete_vectors(
    collection_name: str,
    filter_expr: str,
):
    """Delete vectors matching filter"""
    
    try:
        collection = Collection(collection_name)
        collection.delete(filter_expr)
        logger.info("vectors_deleted", filter=filter_expr)
        
    except Exception as e:
        logger.error("milvus_delete_failed", error=str(e))
        raise


async def check_milvus_health() -> bool:
    """Check Milvus connectivity"""
    
    try:
        client = MilvusClient()
        return client.connected
    except:
        return False