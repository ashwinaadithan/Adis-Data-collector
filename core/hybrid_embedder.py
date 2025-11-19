"""
Universal Hybrid Embedding System
Combines dense (semantic) and sparse (keyword) embeddings for superior retrieval

Architecture:
- Dense: Neural embeddings for semantic similarity (E5-base-v2 universal model)
- Sparse: BM25-style embeddings for exact keyword matching
- Hybrid: Weighted combination with dynamic alpha tuning
"""
import asyncio
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass
import numpy as np
from collections import Counter
import math
from utils.logger import get_logger
from config.settings import get_settings

logger = get_logger(__name__)
settings = get_settings()


@dataclass
class HybridEmbedding:
    """Container for hybrid embedding"""
    dense_vector: List[float]  # 768-dimensional semantic vector
    sparse_vector: Dict[str, float]  # BM25-style keyword weights
    metadata: Dict[str, Any]  # Original text, tokens, etc.


class UniversalHybridEmbedder:
    """
    Universal hybrid embedding system for any data type
    
    Features:
    - Dense: E5-base-v2 (universal, not domain-specific)
    - Sparse: BM25 with TF-IDF weighting
    - Fast: Batch processing, cached tokenization
    - Universal: Works for products, articles, code, etc.
    """
    
    def __init__(self):
        self.dense_model = None
        self.dense_model_type = None
        self._dense_available = False
        
        # BM25 parameters (tuned for general text)
        self.k1 = 1.5  # Term frequency saturation
        self.b = 0.75  # Length normalization
        
        # Document statistics (for BM25)
        self.doc_freqs: Dict[str, int] = {}  # How many docs contain each term
        self.doc_lengths: List[int] = []  # Length of each document
        self.avg_doc_length: float = 0.0
        self.num_docs: int = 0
        
        # Vocabulary (for efficient sparse encoding)
        self.vocabulary: Dict[str, int] = {}  # term -> index
        self.inverse_vocab: Dict[int, str] = {}  # index -> term
        
        logger.info("hybrid_embedder_initialized")
    
    def _load_dense_model(self):
        """Load universal dense embedding model"""
        if self.dense_model is None and not self._dense_available:
            try:
                # Try FastEmbed first (Windows-friendly)
                fastembed_available = False
                
                # Try newer API first (fastembed >= 0.3.0)
                try:
                    from fastembed import TextEmbedding
                    from config.settings import get_settings
                    settings = get_settings()
                    logger.info("attempting_fastembed_modern_api", model=settings.fastembed_model)
                    # Universal model from settings (BGE-base-en-v1.5: 768 dims)
                    self.dense_model = TextEmbedding(model_name=settings.fastembed_model)
                    self.dense_model_type = "fastembed"
                    self._dense_available = True
                    fastembed_available = True
                    logger.info("dense_model_loaded", type="fastembed", model=settings.fastembed_model, dims=settings.embedding_dimension)
                    return
                except ImportError as e:
                    logger.debug("fastembed_modern_api_not_available", reason=str(e))
                except Exception as e:
                    logger.warning("fastembed_modern_api_failed", error=str(e))
                
                # Try older API (fastembed 0.2.x) - NOT USED, always use modern
                # (keeping for reference only)
                # Legacy API is deprecated and not reliable
                
                # Only try sentence-transformers if fastembed completely failed
                if not fastembed_available:
                    logger.info("attempting_sentence_transformers")
                    from sentence_transformers import SentenceTransformer
                    self.dense_model = SentenceTransformer("intfloat/e5-base-v2")
                    self.dense_model_type = "sentence_transformers"
                    self._dense_available = True
                    logger.info("dense_model_loaded", type="sentence_transformers", model="e5-base-v2", dims=768)
                
            except Exception as e:
                logger.error("dense_model_load_failed", error=str(e))
                self._dense_available = False
    
    def tokenize(self, text: str) -> List[str]:
        """
        Tokenize text for sparse embeddings
        
        Strategy:
        - Lowercase normalization
        - Remove special characters
        - Split on whitespace
        - Remove stop words (optional, configurable)
        - Stemming (optional, for better matching)
        """
        import re
        
        # Lowercase
        text = text.lower()
        
        # Remove URLs
        text = re.sub(r'http\S+|www\S+', '', text)
        
        # Remove special characters but keep spaces and alphanumeric
        text = re.sub(r'[^a-z0-9\s]', ' ', text)
        
        # Split and filter
        tokens = text.split()
        
        # Remove very short tokens (likely noise)
        tokens = [t for t in tokens if len(t) > 2]
        
        # Optional: Remove stop words (for better precision)
        # Common stop words that don't help retrieval
        stop_words = {
            'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'her',
            'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his', 'how',
            'its', 'may', 'now', 'own', 'see', 'than', 'that', 'this', 'with'
        }
        tokens = [t for t in tokens if t not in stop_words]
        
        return tokens
    
    def update_statistics(self, texts: List[str]):
        """
        Update BM25 statistics with new documents
        
        This should be called during indexing to build document statistics
        """
        for text in texts:
            tokens = self.tokenize(text)
            self.doc_lengths.append(len(tokens))
            
            # Update document frequency
            unique_tokens = set(tokens)
            for token in unique_tokens:
                self.doc_freqs[token] = self.doc_freqs.get(token, 0) + 1
                
                # Update vocabulary
                if token not in self.vocabulary:
                    idx = len(self.vocabulary)
                    self.vocabulary[token] = idx
                    self.inverse_vocab[idx] = token
        
        self.num_docs += len(texts)
        self.avg_doc_length = sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 0
        
        logger.info(
            "bm25_statistics_updated",
            num_docs=self.num_docs,
            vocab_size=len(self.vocabulary),
            avg_doc_length=self.avg_doc_length,
        )
    
    def compute_bm25_sparse(self, text: str) -> Dict[str, float]:
        """
        Compute BM25 sparse embedding for a single text
        
        Returns:
            Dictionary mapping token -> BM25 weight
        """
        tokens = self.tokenize(text)
        doc_length = len(tokens)
        
        # Compute term frequencies
        term_freqs = Counter(tokens)
        
        # Compute BM25 scores
        sparse_vector = {}
        for term, tf in term_freqs.items():
            # IDF component
            df = self.doc_freqs.get(term, 0)
            if df == 0:
                # Unknown term, give it a default IDF
                idf = math.log((self.num_docs + 1) / 1)
            else:
                idf = math.log((self.num_docs - df + 0.5) / (df + 0.5) + 1.0)
            
            # TF component with saturation and length normalization
            if self.avg_doc_length > 0:
                norm_tf = tf / (tf + self.k1 * (1 - self.b + self.b * (doc_length / self.avg_doc_length)))
            else:
                norm_tf = tf / (tf + self.k1)
            
            # BM25 score
            score = idf * norm_tf
            
            if score > 0:  # Only include non-zero scores
                sparse_vector[term] = float(score)
        
        return sparse_vector
    
    async def embed_dense(self, texts: List[str]) -> List[List[float]]:
        """
        Generate dense embeddings using FastEmbed (BGE-base-en-v1.5)
        
        BGE models work well without prefixes (unlike E5)
        """
        self._load_dense_model()
        
        if not self._dense_available or self.dense_model is None:
            raise Exception("Dense embedding model not available")
        
        # Generate embeddings (no prefix needed for BGE)
        if self.dense_model_type == "fastembed":
            embeddings = list(self.dense_model.embed(texts))
            return [emb.tolist() for emb in embeddings]
        else:
            # sentence-transformers fallback
            embeddings = self.dense_model.encode(
                texts,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            return embeddings.tolist()
    
    async def embed_sparse(self, texts: List[str]) -> List[Dict[str, float]]:
        """Generate sparse embeddings using BM25"""
        return [self.compute_bm25_sparse(text) for text in texts]
    
    async def embed_hybrid(
        self,
        texts: List[str],
        update_stats: bool = True,
    ) -> List[HybridEmbedding]:
        """
        Generate hybrid embeddings (dense + sparse) for texts
        
        Args:
            texts: List of text strings to embed
            update_stats: Whether to update BM25 statistics (set True during indexing)
        
        Returns:
            List of HybridEmbedding objects
        """
        # Update BM25 statistics if indexing
        if update_stats:
            self.update_statistics(texts)
        
        # Generate both embeddings in parallel
        dense_task = self.embed_dense(texts)
        sparse_task = self.embed_sparse(texts)
        
        dense_embeddings, sparse_embeddings = await asyncio.gather(dense_task, sparse_task)
        
        # Combine into hybrid embeddings
        hybrid_embeddings = []
        for text, dense, sparse in zip(texts, dense_embeddings, sparse_embeddings):
            hybrid_embeddings.append(
                HybridEmbedding(
                    dense_vector=dense,
                    sparse_vector=sparse,
                    metadata={
                        "text": text[:500],  # Store first 500 chars for debugging
                        "dense_dim": len(dense),
                        "sparse_dim": len(sparse),
                    },
                )
            )
        
        logger.info(
            "hybrid_embeddings_generated",
            count=len(hybrid_embeddings),
            dense_dim=len(dense_embeddings[0]) if dense_embeddings else 0,
            avg_sparse_terms=sum(len(s) for s in sparse_embeddings) / len(sparse_embeddings) if sparse_embeddings else 0,
        )
        
        return hybrid_embeddings
    
    async def embed_query(self, query: str) -> HybridEmbedding:
        """
        Generate hybrid embedding for a search query
        
        BGE models work well without prefixes
        """
        self._load_dense_model()
        
        if not self._dense_available or self.dense_model is None:
            raise Exception("Dense embedding model not available")
        
        # Dense embedding (no prefix needed for BGE)
        if self.dense_model_type == "fastembed":
            dense_emb = list(self.dense_model.embed([query]))[0].tolist()
        else:
            # sentence-transformers fallback
            dense_emb = self.dense_model.encode(
                [query],
                convert_to_numpy=True,
                show_progress_bar=False,
            )[0].tolist()
        
        # Sparse embedding (no prefix needed)
        sparse_emb = self.compute_bm25_sparse(query)
        
        return HybridEmbedding(
            dense_vector=dense_emb,
            sparse_vector=sparse_emb,
            metadata={"query": query},
        )
    
    def save_statistics(self, filepath: str):
        """Save BM25 statistics to disk for persistence"""
        import json
        
        stats = {
            "doc_freqs": self.doc_freqs,
            "doc_lengths": self.doc_lengths,
            "avg_doc_length": self.avg_doc_length,
            "num_docs": self.num_docs,
            "vocabulary": self.vocabulary,
        }
        
        with open(filepath, 'w') as f:
            json.dump(stats, f)
        
        logger.info("bm25_statistics_saved", filepath=filepath)
    
    def load_statistics(self, filepath: str):
        """Load BM25 statistics from disk"""
        import json
        
        try:
            with open(filepath, 'r') as f:
                stats = json.load(f)
            
            self.doc_freqs = stats["doc_freqs"]
            self.doc_lengths = stats["doc_lengths"]
            self.avg_doc_length = stats["avg_doc_length"]
            self.num_docs = stats["num_docs"]
            self.vocabulary = stats["vocabulary"]
            self.inverse_vocab = {int(v): k for k, v in self.vocabulary.items()}
            
            logger.info("bm25_statistics_loaded", filepath=filepath, num_docs=self.num_docs)
        except Exception as e:
            logger.warning("bm25_statistics_load_failed", error=str(e))


# Global instance
_hybrid_embedder: Optional[UniversalHybridEmbedder] = None


def get_hybrid_embedder() -> UniversalHybridEmbedder:
    """Get or create global hybrid embedder instance"""
    global _hybrid_embedder
    if _hybrid_embedder is None:
        _hybrid_embedder = UniversalHybridEmbedder()
    return _hybrid_embedder

