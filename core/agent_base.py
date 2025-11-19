"""
Base agent implementing ReAct loop skeleton
All agents must inherit from BaseAgent
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
import time
import uuid
from graph.state import AgentState
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ReActStep:
    """Single step in ReAct loop"""
    step_num: int
    thought: str
    action: str
    observation: str
    reflection: str
    timestamp: float = field(default_factory=time.time)


class BaseAgent(ABC):
    """
    Abstract base agent implementing ReAct pattern
    
    All agents must implement:
    - reason(): Analyze state and plan action
    - act(): Execute planned action
    - observe(): Collect results from action
    - reflect(): Evaluate results and decide next step
    """
    
    def __init__(self, agent_id: Optional[str] = None):
        self.agent_id = agent_id or self.__class__.__name__
        self.react_steps: List[ReActStep] = []
    
    async def run(self, state: AgentState) -> AgentState:
        """
        Main entry point - executes ReAct loop
        
        Args:
            state: Current agent state
        
        Returns:
            Updated agent state
        """
        logger.info(
            "agent_run_start",
            agent_id=self.agent_id,
            task_id=state.task_id,
        )
        
        start_time = time.time()
        step_num = 0
        max_steps = 10  # Prevent infinite loops
        
        try:
            while step_num < max_steps:
                step_num += 1
                
                # ReAct loop
                thought = await self.reason(state)
                if thought.get("done", False):
                    logger.info(
                        "agent_complete",
                        agent_id=self.agent_id,
                        steps=step_num,
                    )
                    break
                
                action = await self.act(state, thought)
                observation = await self.observe(state, action)
                reflection = await self.reflect(state, observation)
                
                # Record step
                self.react_steps.append(
                    ReActStep(
                        step_num=step_num,
                        thought=thought.get("reasoning", ""),
                        action=str(action),
                        observation=str(observation),
                        reflection=str(reflection),
                    )
                )
                
                # Update state
                state = self._update_state(state, reflection)
                
                # Check if agent should continue
                if reflection.get("complete", False):
                    break
            
            # Finalize
            state.agent_trace[self.agent_id] = {
                "steps": [
                    {
                        "step": s.step_num,
                        "thought": s.thought,
                        "action": s.action,
                        "observation": s.observation,
                        "reflection": s.reflection,
                    }
                    for s in self.react_steps
                ],
                "duration": time.time() - start_time,
            }
            
            logger.info(
                "agent_run_complete",
                agent_id=self.agent_id,
                duration=time.time() - start_time,
            )
            
            return state
            
        except Exception as e:
            logger.error(
                "agent_run_error",
                agent_id=self.agent_id,
                error=str(e),
            )
            state.errors.append(f"{self.agent_id}: {str(e)}")
            return state
    
    @abstractmethod
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """
        Analyze current state and plan action
        
        Returns:
            Dict with "reasoning" and optionally "done" flag
        """
        pass
    
    @abstractmethod
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """
        Execute planned action
        
        Returns:
            Action result
        """
        pass
    
    @abstractmethod
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """
        Collect and structure observations from action
        
        Returns:
            Structured observations
        """
        pass
    
    @abstractmethod
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate observations and decide next step
        
        Returns:
            Dict with "complete" flag and any state updates
        """
        pass
    
    def _update_state(
        self,
        state: AgentState,
        reflection: Dict[str, Any],
    ) -> AgentState:
        """Update state based on reflection"""
        # Subclasses can override to customize state updates
        return state
    
    def get_trace(self) -> List[Dict[str, Any]]:
        """Get execution trace"""
        return [
            {
                "step": s.step_num,
                "thought": s.thought,
                "action": s.action,
                "observation": s.observation,
                "reflection": s.reflection,
                "timestamp": s.timestamp,
            }
            for s in self.react_steps
        ]