"""
LangGraph workflow builder
Wires agents into conditional graph with supervisor orchestration
"""
from typing import Any, Dict, Literal
from langgraph.graph import StateGraph, END
from graph.state import AgentState
from agents.supervisor_agent import SupervisorAgent
from agents.search_agent import SearchAgent
from agents.verifier_agent import VerifierAgent
from agents.collector_agent import CollectorAgent
from agents.storage_agent import StorageAgent
from utils.logger import get_logger

logger = get_logger(__name__)


# Global supervisor instance for cleanup
_active_supervisor: SupervisorAgent | None = None


def get_active_supervisor() -> SupervisorAgent | None:
    """Get the active supervisor instance for cleanup"""
    return _active_supervisor


def create_workflow() -> StateGraph:
    """
    Build LangGraph workflow
    
    Topology:
        START → supervisor → search → verifier → collector → storage → END
                    ↓
                  (retry/escalate logic with max 3 retries)
    """
    global _active_supervisor
    
    # Initialize agents
    supervisor = SupervisorAgent()
    _active_supervisor = supervisor  # Store for cleanup
    search = SearchAgent()
    verifier = VerifierAgent()
    collector = CollectorAgent()
    storage = StorageAgent()
    
    # Create graph
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("supervisor", supervisor.run)
    workflow.add_node("search", search.run)
    workflow.add_node("verifier", verifier.run)
    workflow.add_node("collector", collector.run)
    workflow.add_node("storage", storage.run)
    
    # Define routing logic
    def route_after_supervisor(state: AgentState) -> str:
        """Supervisor decides next step"""
        
        # Check retry count
        retry_count = state.agent_trace.get("supervisor", {}).get("retry_count", 0)
        
        # Max retries exceeded - fail gracefully
        if retry_count >= 3:
            logger.error("max_retries_exceeded", task_id=state.task_id, retries=retry_count)
            state.mark_failed()
            return END
        
        # Check for critical errors
        if state.errors and "No sources found" in str(state.errors):
            if retry_count >= 2:  # Reduced retry for no sources
                state.mark_failed()
                return END
        
        # Normal flow
        if not state.candidate_sources:
            return "search"
        elif not state.filtered_sources:
            return "verifier"
        elif not state.extracted_records:
            # No records collected yet - go to collector
            return "collector"
        elif not state.verified_records:
            # Records extracted but not stored - go to storage
            return "storage"
        else:
            # We have records - check if we need more
            # Check if we've collected from all sources and have enough records
            collected_count = len(state.extracted_records)
            max_records = state.intent.max_records
            
            # If we have fewer records than max and haven't exhausted all sources, continue
            # But avoid infinite loops by checking if we've already been to collector
            if collected_count < max_records:
                # Check if we've been to collector before (avoid loops)
                collector_runs = state.agent_trace.get("CollectorAgent", {}).get("runs", 0)
                if collector_runs < 2:  # Allow up to 2 collector runs
                    return "collector"
            
            # We have enough records or exhausted attempts
            state.mark_complete()
            return END
    
    def route_after_search(state: AgentState) -> str:
        """After search, go to verifier or fail"""
        if not state.candidate_sources:
            state.add_error("No sources found")
            return "supervisor"  # Try once more
        return "verifier"
    
    def route_after_verifier(state: AgentState) -> str:
        """After verify, go to collector or fail"""
        if not state.filtered_sources:
            state.add_warning("No sources passed verification")
            return END  # Don't retry verification failures
        return "collector"
    
    def route_after_collector(state: AgentState) -> str:
        """After collect, go to storage or continue collecting"""
        # FIRST: Check collector's last reflection status (most important)
        collector_reflection = state.agent_trace.get("CollectorAgent", {}).get("last_reflection", {})
        collector_status = collector_reflection.get("status", "unknown")
        
        # If collector says it's exhausted or complete, ALWAYS go to storage
        if collector_status in ["exhausted", "success", "no_records"]:
            return "storage"
        
        # If no records extracted, check retry limits
        if not state.extracted_records:
            collector_runs = state.agent_trace.get("CollectorAgent", {}).get("runs", 0)
            if collector_runs >= 2:  # Max attempts reached
                state.add_error("No records extracted after multiple attempts")
                return END
            # Try supervisor to decide next step (retry search/verification)
            return "supervisor"
        
        # Check if we have enough records
        max_records = state.intent.max_records
        collected_count = len(state.extracted_records)
        
        # If we have enough records, go to storage
        if collected_count >= max_records:
            return "storage"
        
        # Check if we should continue collecting
        collector_runs = state.agent_trace.get("CollectorAgent", {}).get("runs", 0)
        if collector_runs >= 3:  # Max attempts reached
            # Store what we have
            return "storage"
        
        # If collector says "continuing", allow one more attempt
        if collector_status == "continuing":
            # Still need more records - check if we can collect more
            if collected_count > 0 and collected_count < max_records:
                # Check if we've processed all sources
                if collected_count < len(state.filtered_sources):
                    # We might get more records from remaining sources
                    # But limit to avoid infinite loops
                    if collector_runs < 2:  # Only allow 2 total runs
                        return "supervisor"  # Go back to supervisor to potentially retry
                    else:
                        # Max runs reached, store what we have
                        return "storage"
                else:
                    # We've processed all sources, store what we have
                    return "storage"
        
        # Default: store what we have
        return "storage"
    
    def route_after_storage(state: AgentState) -> str:
        """After storage, complete or escalate"""
        # If any records were persisted (even without embeddings), consider it success
        if state.verified_records:
            state.mark_complete()
            return END
        elif state.extracted_records:
            # Records extracted but storage failed - still mark as complete with warning
            state.add_warning("Records extracted but storage partially failed")
            state.status = "needs_review"
            return END
        else:
            state.add_error("Storage failed - no records persisted")
            return END  # Don't retry storage failures
    
    # Add edges
    workflow.set_entry_point("supervisor")
    
    workflow.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "search": "search",
            "verifier": "verifier",
            "collector": "collector",
            "storage": "storage",
            END: END,
        },
    )
    
    workflow.add_conditional_edges(
        "search",
        route_after_search,
        {
            "verifier": "verifier",
            "supervisor": "supervisor",
        },
    )
    
    workflow.add_conditional_edges(
        "verifier",
        route_after_verifier,
        {
            "collector": "collector",
            END: END,
        },
    )
    
    workflow.add_conditional_edges(
        "collector",
        route_after_collector,
        {
            "storage": "storage",
            "supervisor": "supervisor",  # Allow routing back to supervisor
            END: END,
        },
    )
    
    workflow.add_conditional_edges(
        "storage",
        route_after_storage,
        {
            END: END,
        },
    )
    
    return workflow


def compile_workflow() -> Any:
    """Compile workflow for execution"""
    workflow = create_workflow()
    # Increase recursion limit but not infinite
    return workflow.compile(checkpointer=None, debug=False)