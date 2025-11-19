"""
SupervisorAgent: Orchestrates workflow and manages background workers
"""
import asyncio
import uuid
from datetime import datetime
from typing import Any, Dict
from core.agent_base import BaseAgent
from graph.state import AgentState
from utils.logger import get_logger
from db.neon_client import save_trace

logger = get_logger(__name__)


class SupervisorAgent(BaseAgent):
    """
    Orchestrates multi-agent workflow
    - Builds execution plan
    - Manages DB writer queue
    - Starts background workers (embedder)
    - Handles retries and escalation
    """
    
    def __init__(self):
        super().__init__("SupervisorAgent")
        self.db_writer_queue: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self.embedder_queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        self.workers_started = False
        self.worker_tasks: list[asyncio.Task] = []
        self.shutdown_flag = False
    
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """Analyze state and plan execution"""
        
        # First run - initialize
        if not self.workers_started:
            await self._start_workers()
            self.workers_started = True
        
        # Check current progress
        if state.status == "complete":
            return {"reasoning": "Workflow complete", "done": True}
        
        if state.status == "failed":
            retry_count = state.agent_trace.get("supervisor", {}).get("retry_count", 0)
            if retry_count >= 3:
                return {"reasoning": "Max retries exceeded", "done": True}
            
            return {
                "reasoning": f"Retry attempt {retry_count + 1}/3",
                "done": False,
                "action": "retry",
            }
        
        # Determine next phase
        if not state.candidate_sources:
            return {"reasoning": "Need to discover sources", "action": "search"}
        elif not state.filtered_sources:
            return {"reasoning": "Need to verify sources", "action": "verify"}
        elif not state.extracted_records:
            return {"reasoning": "Need to collect data", "action": "collect"}
        elif not state.verified_records:
            return {"reasoning": "Need to store data", "action": "store"}
        else:
            return {"reasoning": "Pipeline complete", "done": True}
    
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """Execute supervision actions"""
        
        action = thought.get("action")
        
        if action == "retry":
            # Increment retry counter
            if "supervisor" not in state.agent_trace:
                state.agent_trace["supervisor"] = {}
            
            retry_count = state.agent_trace["supervisor"].get("retry_count", 0)
            state.agent_trace["supervisor"]["retry_count"] = retry_count + 1
            
            # Clear errors for retry
            state.errors = []
            state.status = "running"
            
            return {"action": "retry", "count": retry_count + 1}
        
        # Prepare for next agent
        return {"action": action, "ready": True}
    
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """Observe system state"""
        
        return {
            "candidate_sources": len(state.candidate_sources),
            "filtered_sources": len(state.filtered_sources),
            "extracted_records": len(state.extracted_records),
            "verified_records": len(state.verified_records),
            "errors": len(state.errors),
            "warnings": len(state.warnings),
        }
    
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate progress and decide completion"""
        
        # Save trace periodically
        try:
            await save_trace(state)
        except Exception as e:
            logger.error("trace_save_failed", error=str(e))
        
        # Check completion criteria
        if observation["verified_records"] > 0:
            return {"complete": True, "status": "success"}
        
        if observation["errors"] > 0:
            return {"complete": False, "status": "retry_needed"}
        
        return {"complete": False, "status": "continue"}
    
    async def _start_workers(self):
        """Start background worker tasks"""
        logger.info("starting_background_workers")
        
        # Start DB writer worker
        db_task = asyncio.create_task(self._db_writer_worker())
        self.worker_tasks.append(db_task)
        
        # Start embedder worker
        embedder_task = asyncio.create_task(self._embedder_worker())
        self.worker_tasks.append(embedder_task)
        
        logger.info("background_workers_started")
    
    async def shutdown_workers(self):
        """Gracefully shutdown background workers"""
        logger.info("shutting_down_background_workers")
        self.shutdown_flag = True
        
        # Cancel all worker tasks
        for task in self.worker_tasks:
            if not task.done():
                task.cancel()
        
        # Wait for tasks to finish (with timeout)
        if self.worker_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self.worker_tasks, return_exceptions=True),
                    timeout=5.0
                )
            except asyncio.TimeoutError:
                logger.warning("worker_shutdown_timeout")
            except Exception as e:
                logger.warning("worker_shutdown_error", error=str(e))
        
        self.worker_tasks.clear()
        self.workers_started = False
        logger.info("background_workers_shutdown")
    
    async def _db_writer_worker(self):
        """Background task for serialized DB writes"""
        logger.info("db_writer_worker_started")
        
        while not self.shutdown_flag:
            try:
                # Get write task from queue with timeout to check shutdown flag
                try:
                    task = await asyncio.wait_for(
                        self.db_writer_queue.get(),
                        timeout=1.0
                    )
                    
                    # Execute write operation
                    await task["func"](*task["args"], **task["kwargs"])
                    
                    self.db_writer_queue.task_done()
                except asyncio.TimeoutError:
                    # Check shutdown flag periodically
                    continue
                
            except asyncio.CancelledError:
                logger.info("db_writer_worker_cancelled")
                break
            except Exception as e:
                logger.error("db_writer_error", error=str(e))
                await asyncio.sleep(1)
        
        # Process remaining items in queue before shutdown
        while not self.db_writer_queue.empty():
            try:
                task = await asyncio.wait_for(
                    self.db_writer_queue.get(),
                    timeout=0.5
                )
                await task["func"](*task["args"], **task["kwargs"])
                self.db_writer_queue.task_done()
            except (asyncio.TimeoutError, asyncio.CancelledError):
                break
            except Exception as e:
                logger.error("db_writer_error", error=str(e))
        
        logger.info("db_writer_worker_stopped")
    
    async def _embedder_worker(self):
        """Background task for embedding generation"""
        from config.settings import get_settings
        
        settings = get_settings()
        logger.info("embedder_worker_started")
        
        while not self.shutdown_flag:
            try:
                # Batch embeddings
                batch = []
                try:
                    # Collect batch
                    for _ in range(settings.embedder_worker_batch_size):
                        if self.shutdown_flag:
                            break
                        task = await asyncio.wait_for(
                            self.embedder_queue.get(),
                            timeout=settings.embedder_worker_interval,
                        )
                        batch.append(task)
                except asyncio.TimeoutError:
                    pass
                
                if batch:
                    # Process batch
                    await self._process_embedding_batch(batch)
                    
                    for _ in batch:
                        self.embedder_queue.task_done()
                
                if not self.shutdown_flag:
                    await asyncio.sleep(0.1)
                
            except asyncio.CancelledError:
                logger.info("embedder_worker_cancelled")
                break
            except Exception as e:
                logger.error("embedder_worker_error", error=str(e))
                if not self.shutdown_flag:
                    await asyncio.sleep(1)
        
        # Process remaining items in queue before shutdown
        batch = []
        while not self.embedder_queue.empty() and len(batch) < settings.embedder_worker_batch_size:
            try:
                task = await asyncio.wait_for(
                    self.embedder_queue.get(),
                    timeout=0.5
                )
                batch.append(task)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                break
        
        if batch:
            try:
                await self._process_embedding_batch(batch)
                for _ in batch:
                    self.embedder_queue.task_done()
            except Exception as e:
                logger.error("final_embedding_batch_failed", error=str(e))
        
        logger.info("embedder_worker_stopped")
    
    async def _process_embedding_batch(self, batch: list):
        """Process batch of embedding tasks"""
        from core.model_mesh import get_model_mesh
        from db.milvus_client import insert_vectors
        
        try:
            model_mesh = get_model_mesh()
            
            # Extract texts
            texts = [task["text"] for task in batch]
            
            # Generate embeddings
            result = await model_mesh.route(
                task_type="embedding",
                payload={"texts": texts},
            )
            
            embeddings = result["result"]
            
            # Insert to Milvus
            for task, embedding in zip(batch, embeddings):
                await insert_vectors(
                    collection_name=task["collection"],
                    vectors=[embedding],
                    metadata=[task["metadata"]],
                )
            
            logger.info("embedding_batch_processed", count=len(batch))
            
        except Exception as e:
            logger.error("embedding_batch_failed", error=str(e))