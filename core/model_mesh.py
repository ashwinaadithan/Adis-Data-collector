"""
Lightweight model router with fallback logic and metrics tracking
Routes tasks to appropriate models based on task type and performance
"""
import time
from typing import Any, Dict, List, Optional, Literal
from dataclasses import dataclass, field
from collections import defaultdict
from config.settings import get_settings
from utils.logger import get_logger
import httpx

logger = get_logger(__name__)
settings = get_settings()


TaskType = Literal["embedding", "verify", "summarize", "generate", "fuzzy_match"]


@dataclass
class ModelConfig:
    """Configuration for a single model endpoint"""
    name: str
    endpoint: str
    task_types: List[TaskType]
    priority: int = 1  # Lower = higher priority
    timeout: int = 30
    max_retries: int = 2
    api_key: Optional[str] = None
    

@dataclass
class ModelMetrics:
    """Performance metrics for a model"""
    total_calls: int = 0
    success_calls: int = 0
    failed_calls: int = 0
    total_latency: float = 0.0
    last_error: Optional[str] = None
    last_success: Optional[float] = None
    
    @property
    def success_rate(self) -> float:
        if self.total_calls == 0:
            return 1.0
        return self.success_calls / self.total_calls
    
    @property
    def avg_latency(self) -> float:
        if self.success_calls == 0:
            return 0.0
        return self.total_latency / self.success_calls


class ModelMesh:
    """
    Lightweight model router with fallback and metrics
    """
    
    def __init__(self):
        self.models: Dict[str, ModelConfig] = {}
        self.metrics: Dict[str, ModelMetrics] = defaultdict(ModelMetrics)
        self.embedding_model: Optional[Any] = None
        self._embedding_available = False
        self._setup_models()
    
    def _setup_models(self):
        """Initialize model configurations"""
        
        # Embedding model (local) - lazy loaded
        self.models["embedding_local"] = ModelConfig(
            name="embedding_local",
            endpoint="local",
            task_types=["embedding"],
            priority=1,
        )
        
        # Primary LLM (EC2) - Use for all LLM tasks
        if settings.ec2_llm_endpoint:
            self.models["ec2_llm"] = ModelConfig(
                name="ec2_llm",
                endpoint=settings.ec2_llm_endpoint,
                task_types=["verify", "fuzzy_match", "summarize", "generate"],
                priority=1,  # Highest priority - use EC2 first
                timeout=60,
            )
        
        # OpenAI (fallback only for embeddings, not LLM tasks)
        if settings.openai_api_key:
            self.models["openai_gpt"] = ModelConfig(
                name="openai_gpt",
                endpoint="https://api.openai.com/v1/chat/completions",
                task_types=["embedding"],  # Only for embeddings, EC2 handles LLM tasks
                priority=2,
                timeout=30,
                api_key=settings.openai_api_key,
            )
        
        # Anthropic (fallback)
        if settings.anthropic_api_key:
            self.models["anthropic_claude"] = ModelConfig(
                name="anthropic_claude",
                endpoint="https://api.anthropic.com/v1/messages",
                task_types=["verify", "fuzzy_match", "summarize", "generate"],
                priority=3,
                timeout=30,
                api_key=settings.anthropic_api_key,
            )
        
        logger.info("model_mesh_initialized", models=list(self.models.keys()))
    
    def _load_embedding_model(self):
        """Lazy load embedding model - with error handling"""
        if self.embedding_model is None and not self._embedding_available:
            try:
                logger.info("loading_embedding_model", model=settings.embedding_model)
                
                # Try fastembed first (Windows-friendly, no PyTorch)
                try:
                    from fastembed import TextEmbedding
                    # Use E5-base-v2: Universal model for ALL domains (not e-commerce specific)
                    self.embedding_model = TextEmbedding(model_name=settings.fastembed_model)
                    self._embedding_available = True
                    self._embedding_type = "fastembed"
                    logger.info(
                        "embedding_model_loaded",
                        type="fastembed",
                        model=settings.fastembed_model,
                        dims=settings.embedding_dimension,
                        universal=True,
                    )
                    return
                except ImportError:
                    logger.debug("fastembed_not_available", reason="not installed")
                except Exception as e:
                    logger.debug("fastembed_load_failed", error=str(e))
                
                # Fallback to sentence-transformers (requires PyTorch)
                from sentence_transformers import SentenceTransformer
                self.embedding_model = SentenceTransformer(settings.embedding_model)
                self._embedding_available = True
                self._embedding_type = "sentence_transformers"
                logger.info("embedding_model_loaded", type="sentence_transformers")
                
            except Exception as e:
                logger.warning("embedding_model_load_failed", error=str(e))
                logger.warning("falling_back_to_openai_embeddings")
                self._embedding_available = False
                self._embedding_type = None
    
    async def route(
        self,
        task_type: TaskType,
        payload: Dict[str, Any],
        prefer_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Route task to appropriate model with fallback
        
        Args:
            task_type: Type of task to route
            payload: Task-specific payload
            prefer_model: Preferred model name (optional)
        
        Returns:
            Model response
        """
        
        # Get candidate models
        candidates = self._get_candidates(task_type, prefer_model)
        
        if not candidates:
            raise ValueError(f"No models available for task_type: {task_type}")
        
        # Try each candidate in order
        last_error = None
        for model_config in candidates:
            try:
                start_time = time.time()
                
                # Route to appropriate handler
                if task_type == "embedding":
                    result = await self._handle_embedding(model_config, payload)
                else:
                    result = await self._handle_llm_call(model_config, task_type, payload)
                
                # Record success
                latency = time.time() - start_time
                self._record_success(model_config.name, latency)
                
                return {
                    "model": model_config.name,
                    "latency": latency,
                    "result": result,
                }
                
            except Exception as e:
                last_error = e
                self._record_failure(model_config.name, str(e))
                logger.warning(
                    "model_call_failed",
                    model=model_config.name,
                    task_type=task_type,
                    error=str(e),
                )
                continue
        
        # All models failed
        raise Exception(f"All models failed for {task_type}: {last_error}")
    
    def _get_candidates(
        self,
        task_type: TaskType,
        prefer_model: Optional[str],
    ) -> List[ModelConfig]:
        """Get ordered list of candidate models"""
        
        # Filter models by task type
        candidates = [
            model for model in self.models.values()
            if task_type in model.task_types
        ]
        
        # Prioritize preferred model
        if prefer_model and prefer_model in self.models:
            candidates = [self.models[prefer_model]] + [
                m for m in candidates if m.name != prefer_model
            ]
        else:
            # Sort by priority and success rate
            candidates.sort(
                key=lambda m: (
                    m.priority,
                    -self.metrics[m.name].success_rate,
                )
            )
        
        return candidates
    
    async def _handle_embedding(
        self,
        model_config: ModelConfig,
        payload: Dict[str, Any],
    ) -> List[float]:
        """Handle embedding generation with fallback"""
        
        texts = payload.get("texts", [])
        if isinstance(texts, str):
            texts = [texts]
        
        # Try local model first
        if model_config.name == "embedding_local":
            self._load_embedding_model()
            
            if self.embedding_model:
                # Handle different embedding library APIs
                if getattr(self, '_embedding_type', None) == "fastembed":
                    # FastEmbed returns a generator, convert to list
                    embeddings = list(self.embedding_model.embed(texts))
                    if len(texts) == 1:
                        return embeddings[0].tolist()
                    return [emb.tolist() for emb in embeddings]
                else:
                    # Sentence-transformers
                    embeddings = self.embedding_model.encode(
                        texts,
                        convert_to_numpy=True,
                        show_progress_bar=False,
                    )
                    if len(texts) == 1:
                        return embeddings[0].tolist()
                    return embeddings.tolist()
            else:
                # Fall through to API-based embedding
                raise Exception("Local embedding model not available")
        
        # Use OpenAI embeddings API
        elif model_config.name == "openai_gpt":
            return await self._openai_embeddings(model_config, texts)
        
        else:
            raise Exception(f"Model {model_config.name} does not support embeddings")
    
    async def _openai_embeddings(
        self,
        model_config: ModelConfig,
        texts: List[str],
    ) -> List[float]:
        """Use OpenAI embeddings API"""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={
                    "Authorization": f"Bearer {model_config.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "text-embedding-ada-002",
                    "input": texts,
                },
            )
            response.raise_for_status()
            data = response.json()
            
            embeddings = [item["embedding"] for item in data["data"]]
            
            if len(texts) == 1:
                return embeddings[0]
            return embeddings
    
    async def _handle_llm_call(
        self,
        model_config: ModelConfig,
        task_type: TaskType,
        payload: Dict[str, Any],
    ) -> Any:
        """Handle LLM API call"""
        
        # Build request based on endpoint type
        if "openai.com" in model_config.endpoint:
            return await self._call_openai(model_config, payload)
        elif "anthropic.com" in model_config.endpoint:
            return await self._call_anthropic(model_config, payload)
        else:
            return await self._call_generic_llm(model_config, payload)
    
    async def _call_openai(
        self,
        model_config: ModelConfig,
        payload: Dict[str, Any],
    ) -> str:
        """Call OpenAI API"""
        async with httpx.AsyncClient(timeout=model_config.timeout) as client:
            response = await client.post(
                model_config.endpoint,
                headers={
                    "Authorization": f"Bearer {model_config.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openai_model,
                    "messages": payload.get("messages", []),
                    "temperature": payload.get("temperature", 0.3),
                    "max_tokens": payload.get("max_tokens", 500),
                },
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    
    async def _call_anthropic(
        self,
        model_config: ModelConfig,
        payload: Dict[str, Any],
    ) -> str:
        """Call Anthropic API"""
        async with httpx.AsyncClient(timeout=model_config.timeout) as client:
            response = await client.post(
                model_config.endpoint,
                headers={
                    "x-api-key": model_config.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "claude-3-haiku-20240307",
                    "messages": payload.get("messages", []),
                    "max_tokens": payload.get("max_tokens", 500),
                    "temperature": payload.get("temperature", 0.3),
                },
            )
            response.raise_for_status()
            data = response.json()
            return data["content"][0]["text"]
    
    async def _call_generic_llm(
        self,
        model_config: ModelConfig,
        payload: Dict[str, Any],
    ) -> str:
        """Call generic LLM endpoint (EC2) - supports both prompt and messages format"""
        # Convert messages to prompt if needed
        prompt = payload.get("prompt", "")
        if not prompt and "messages" in payload:
            # Convert chat messages to prompt format
            messages = payload.get("messages", [])
            prompt_parts = []
            for msg in messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if role == "system":
                    prompt_parts.append(f"System: {content}")
                elif role == "user":
                    prompt_parts.append(f"User: {content}")
                elif role == "assistant":
                    prompt_parts.append(f"Assistant: {content}")
            prompt = "\n\n".join(prompt_parts)
            # Ensure prompt ends with assistant response marker if last message was from user
            if prompt_parts and not prompt_parts[-1].startswith("Assistant:"):
                prompt += "\n\nAssistant:"
        
        async with httpx.AsyncClient(timeout=model_config.timeout) as client:
            response = await client.post(
                model_config.endpoint,
                json={
                    "prompt": prompt,
                    "max_tokens": payload.get("max_tokens", 500),
                    "temperature": payload.get("temperature", 0.3),
                    "stop": payload.get("stop", []),
                },
            )
            response.raise_for_status()
            data = response.json()
            # Handle different response formats
            result = data.get("content", data.get("completion", data.get("text", "")))
            # If result is a list (some APIs return list), get first item
            if isinstance(result, list) and result:
                result = result[0] if isinstance(result[0], str) else result[0].get("text", "")
            return result if isinstance(result, str) else str(result)
    
    def _record_success(self, model_name: str, latency: float):
        """Record successful model call"""
        metrics = self.metrics[model_name]
        metrics.total_calls += 1
        metrics.success_calls += 1
        metrics.total_latency += latency
        metrics.last_success = time.time()
    
    def _record_failure(self, model_name: str, error: str):
        """Record failed model call"""
        metrics = self.metrics[model_name]
        metrics.total_calls += 1
        metrics.failed_calls += 1
        metrics.last_error = error
    
    def get_metrics(self) -> Dict[str, Dict[str, Any]]:
        """Get metrics for all models"""
        return {
            name: {
                "total_calls": metrics.total_calls,
                "success_rate": metrics.success_rate,
                "avg_latency": metrics.avg_latency,
                "last_error": metrics.last_error,
            }
            for name, metrics in self.metrics.items()
        }
    
    async def health_check(self) -> Dict[str, bool]:
        """Check health of all models"""
        health = {}
        
        for model_name, model_config in self.models.items():
            if model_name == "embedding_local":
                try:
                    self._load_embedding_model()
                    health[model_name] = self._embedding_available
                except:
                    health[model_name] = False
            else:
                # Simple ping test
                health[model_name] = True  # Assume healthy, will fail on first use
        
        return health


# Global model mesh instance
_model_mesh: Optional[ModelMesh] = None


def get_model_mesh() -> ModelMesh:
    """Get or create global model mesh instance"""
    global _model_mesh
    if _model_mesh is None:
        _model_mesh = ModelMesh()
    return _model_mesh