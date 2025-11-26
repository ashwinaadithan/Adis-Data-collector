"""
Structured logging with rich formatting
"""
import sys
import logging
from typing import Any, Dict, Optional, Callable
import structlog
from rich.logging import RichHandler
from config.settings import get_settings

settings = get_settings()

# Global broadcast callback for real-time WebSocket updates
BROADCAST_CALLBACK: Optional[Callable[[Dict[str, Any]], None]] = None


def broadcast_processor(logger, method_name, event_dict):
    """Processor that broadcasts log events via callback if set"""
    if BROADCAST_CALLBACK is not None:
        try:
            BROADCAST_CALLBACK(event_dict)
        except Exception as e:
            # Don't let broadcast errors break logging
            print(f"Broadcast error: {e}")
    return event_dict


def get_logger(name: str) -> structlog.BoundLogger:
    """Get configured logger instance"""
    
    # Configure standard logging
    logging.basicConfig(
        level=logging.INFO if not settings.debug else logging.DEBUG,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(
                rich_tracebacks=True,
                markup=True,
                show_time=True,
                show_path=settings.debug,
            )
        ],
    )
    
    # Configure structlog
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            broadcast_processor,  # Add broadcast processor
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    return structlog.get_logger(name)