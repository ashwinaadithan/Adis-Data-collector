"""
WebSocket Broadcast Processor for Structlog
Intercepts agent logs and broadcasts them via WebSocket
"""
import asyncio
from typing import Any, Dict


class WebSocketBroadcastProcessor:
    """
    Structlog processor that broadcasts agent events via WebSocket
    """
    
    def __init__(self, manager, task_id: str):
        self.manager = manager
        self.task_id = task_id
        
    def __call__(self, logger, method_name, event_dict):
        """Process log event and broadcast via WebSocket if relevant"""
        try:
            event = event_dict.get('event')
            
            if not event:
                return event_dict
                
            # Get or create event loop
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                # No event loop, skip broadcasting
                return event_dict
                
            # Parse agent events and broadcast appropriate WebSocket messages
            if event == "agent_run_start":
                agent_id = event_dict.get('agent_id', 'unknown')
                asyncio.create_task(self._broadcast_agent_start(agent_id))
                
            elif event == "agent_run_complete":
                agent_id = event_dict.get('agent_id', 'unknown')
                duration = event_dict.get('duration', 0)
                asyncio.create_task(self._broadcast_agent_complete(agent_id, duration))
                
            elif event == "tavily_search_success":
                count = event_dict.get('count', 0)
                asyncio.create_task(self._broadcast_search_complete(count))
                
            elif event == "sources_saved":
                count = event_dict.get('count', 0)
                asyncio.create_task(self._broadcast_sources_saved(count))
                
            elif event == "collection_from_sources":
                total = event_dict.get('total_records', 0)
                asyncio.create_task(self._broadcast_collection_progress(total))
                
        except Exception as e:
            # Don't let processor errors break logging
            print(f"WebSocketBroadcastProcessor error: {e}")
            
        return event_dict
            
    async def _broadcast_agent_start(self, agent_id: str):
        """Broadcast agent start event"""
        # Clean agent name (remove "Agent" suffix)
        agent_name = agent_id.replace("Agent", "").lower()
        
        await self.manager.send_message(self.task_id, {
            "type": "agent_status",
            "agent": agent_name,
            "status": "working",
            "message": f"{agent_id} is processing",
            "progress": 0.5
        })
        
    async def _broadcast_agent_complete(self, agent_id: str, duration: float):
        """Broadcast agent complete event"""
        agent_name = agent_id.replace("Agent", "").lower()
        
        await self.manager.send_message(self.task_id, {
            "type": "agent_status",
            "agent": agent_name,
            "status": "complete",
            "message": f"{agent_id} completed ({duration:.1f}s)",
            "progress": 1.0
        })
        
    async def _broadcast_search_complete(self, count: int):
        """Broadcast search complete with sources found"""
        await self.manager.send_message(self.task_id, {
            "type": "agent_status",
            "agent": "search",
            "status": "complete",
            "message": f"Found {count} sources",
            "progress": 1.0,
            "sourcesFound": count
        })
        
    async def _broadcast_sources_saved(self, count: int):
        """Broadcast sources saved to database"""  
        await self.manager.send_message(self.task_id, {
            "type": "progress",
            "stage": "verification",
            "message": f"{count} sources verified and saved"
        })
        
    async def _broadcast_collection_progress(self, total: int):
        """Broadcast collection progress"""
        await self.manager.send_message(self.task_id, {
            "type": "progress",
            "stage": "collection",
            "message": f"Collected {total} records"
        })


def get_websocket_processor(manager, task_id: str):
    """Get configured WebSocket broadcast processor"""
    return WebSocketBroadcastProcessor(manager, task_id)
