"""
WebSocket Broadcaster Utility

Helper functions for agents to broadcast real-time updates
through WebSocket connections.

Usage in agents:
    from utils.websocket_broadcaster import AgentBroadcaster
    
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.status("search", "working", "Searching sources...")
    await broadcaster.log("info", "search", "Found 10 sources")
    await broadcaster.progress(5)
"""
from typing import Optional
from datetime import datetime


class AgentBroadcaster:
    """
    Simplified broadcaster for agent use
    
    Automatically handles connection to WebSocket manager
    and formats messages correctly.
    """
    
    def __init__(self, task_id: str):
        """
        Initialize broadcaster for a specific task
        
        Args:
            task_id: The collection task ID
        """
        self.task_id = task_id
        self._manager = None
    
    @property
    def manager(self):
        """Lazy load the WebSocket manager"""
        if self._manager is None:
            try:
                # Import here to avoid circular dependencies
                from mcp_server import manager
                self._manager = manager
            except ImportError:
                # Fallback: broadcaster is disabled if server not available
                pass
        return self._manager
    
    async def status(
        self,
        agent: str,
        status: str,
        message: str,
        progress: float = 0.0
    ):
        """
        Broadcast agent status update
        
        Args:
            agent: Agent name (search, verifier, collector, storage, mcp)
            status: Status (idle, working, complete, error)
            message: Status message
            progress: Progress from 0.0 to 1.0
        """
        if self.manager:
            await self.manager.send_message(self.task_id, {
                "type": "agent_status",
                "agent": agent,
                "status": status,
                "message": message,
                "progress": progress
            })
    
    async def log(
        self,
        level: str,
        agent: str,
        message: str
    ):
        """
        Broadcast log message
        
        Args:
            level: Log level (info, warning, error)
            agent: Agent name
            message: Log message
        """
        if self.manager:
            await self.manager.send_message(self.task_id, {
                "type": "log",
                "level": level,
                "agent": agent,
                "message": message,
                "timestamp": datetime.now().isoformat()
            })
    
    async def progress(
        self,
        records_collected: int,
        status: str = "running"
    ):
        """
        Broadcast progress update
        
        Args:
            records_collected: Number of records collected so far
            status: Collection status (running, complete, error)
        """
        if self.manager:
            await self.manager.send_message(self.task_id, {
                "type": "progress",
                "records_collected": records_collected,
                "status": status
            })
    
    async def complete(
        self,
        total_records: int,
        published_records: int
    ):
        """
        Broadcast completion notification
        
        Args:
            total_records: Total records collected
            published_records: Records published to RAG
        """
        if self.manager:
            await self.manager.send_message(self.task_id, {
                "type": "complete",
                "total_records": total_records,
                "records": total_records,
                "published": published_records
            })
    
    async def error(
        self,
        error_message: str
    ):
        """
        Broadcast error notification
        
        Args:
            error_message: Error description
        """
        if self.manager:
            await self.manager.send_message(self.task_id, {
                "type": "error",
                "error": error_message
            })


# Standalone functions for backward compatibility
async def broadcast_agent_status(
    task_id: str,
    agent: str,
    status: str,
    message: str,
    progress: float = 0.0
):
    """Standalone function to broadcast agent status"""
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.status(agent, status, message, progress)


async def broadcast_log(
    task_id: str,
    level: str,
    agent: str,
    message: str
):
    """Standalone function to broadcast log"""
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.log(level, agent, message)


async def broadcast_progress(
    task_id: str,
    records_collected: int,
    status: str = "running"
):
    """Standalone function to broadcast progress"""
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.progress(records_collected, status)


async def broadcast_complete(
    task_id: str,
    total_records: int,
    published_records: int
):
    """Standalone function to broadcast completion"""
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.complete(total_records, published_records)


async def broadcast_error(
    task_id: str,
    error_message: str
):
    """Standalone function to broadcast error"""
    broadcaster = AgentBroadcaster(task_id)
    await broadcaster.error(error_message)

