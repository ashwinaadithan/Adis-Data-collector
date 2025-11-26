"""
Async database engine and session management for NeonDB
CRITICAL: All DB operations must use async context managers
"""
import asyncio
from typing import AsyncGenerator
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy.pool import NullPool, AsyncAdaptedQueuePool
from sqlalchemy.orm import declarative_base
from sqlalchemy import text
from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

# SQLAlchemy Base
Base = declarative_base()

# Global engine and session maker
_engine: AsyncEngine | None = None
_async_session_maker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Get or create async engine (singleton)"""
    global _engine
    if _engine is None:
        # Ensure the URL uses the async driver (asyncpg)
        db_url = settings.neon_database_url
        if db_url.startswith("postgresql://"):
            db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif not db_url.startswith("postgresql+asyncpg://"):
            # If it's already asyncpg or another async driver, keep it
            pass
        
        _engine = create_async_engine(
            db_url,
            poolclass=AsyncAdaptedQueuePool,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_pre_ping=True,
            echo=settings.db_echo,
            pool_recycle=3600,
            connect_args={
                "server_settings": {"jit": "off"},
                "command_timeout": 60,
            },
        )
        logger.info("async_engine_created", pool_size=settings.db_pool_size, url=db_url.split('@')[0] + '@***')
    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Get or create async session maker (singleton)"""
    global _async_session_maker
    if _async_session_maker is None:
        engine = get_engine()
        _async_session_maker = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
        logger.info("async_session_maker_created")
    return _async_session_maker


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Async context manager for database sessions
    
    Usage:
        async with get_session() as session:
            async with session.begin():
                result = await session.execute(stmt)
    """
    session_maker = get_session_maker()
    session = session_maker()
    try:
        yield session
    except Exception as e:
        await session.rollback()
        logger.error("session_error", error=str(e))
        raise
    finally:
        await session.close()


async def init_db() -> None:
    """Initialize database tables"""
    from db.models import (
        Source,
        Item,
        Provenance,
        Trace,
        Feedback,
        ModelMetric,
        Session,
    )
    
    engine = get_engine()
    
    async with engine.begin() as conn:
        logger.info("creating_database_tables")
        await conn.run_sync(Base.metadata.create_all)
        logger.info("database_tables_created")
        
        # Migration: Add session_id column if it doesn't exist
        try:
            await conn.execute(text("""
                DO $$ 
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM information_schema.columns 
                        WHERE table_name='items' AND column_name='session_id'
                    ) THEN
                        ALTER TABLE items ADD COLUMN session_id VARCHAR(100);
                        CREATE INDEX IF NOT EXISTS idx_items_session_id ON items(session_id);
                    END IF;
                END $$;
            """))
            logger.info("database_migration_completed", migration="session_id_column")
        except Exception as e:
            logger.warning("database_migration_failed", error=str(e), migration="session_id_column")
        
        # Migration: Fix extraction_method column length if it's too short
        try:
            await conn.execute(text("""
                DO $$ 
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.columns 
                        WHERE table_name='items' AND column_name='extraction_method'
                        AND character_maximum_length < 50
                    ) THEN
                        ALTER TABLE items ALTER COLUMN extraction_method TYPE VARCHAR(50);
                    END IF;
                END $$;
            """))
            logger.info("database_migration_completed", migration="extraction_method_column_length")
        except Exception as e:
            logger.warning("database_migration_failed", error=str(e), migration="extraction_method_column_length")


async def drop_db() -> None:
    """Drop all database tables (use with caution)"""
    engine = get_engine()
    
    async with engine.begin() as conn:
        logger.warning("dropping_database_tables")
        await conn.run_sync(Base.metadata.drop_all)
        logger.warning("database_tables_dropped")


async def check_db_health() -> dict:
    """Check database connectivity and health"""
    try:
        async with get_session() as session:
            async with session.begin():
                result = await session.execute(text("SELECT 1"))
                row = result.scalar()
                
                if row == 1:
                    return {
                        "status": "healthy",
                        "database": "neondb",
                        "driver": "asyncpg",
                    }
    except Exception as e:
        logger.error("db_health_check_failed", error=str(e))
        return {
            "status": "unhealthy",
            "error": str(e),
        }


async def close_db() -> None:
    """Close database connections (cleanup)"""
    global _engine, _async_session_maker
    
    if _engine:
        await _engine.dispose()
        logger.info("database_engine_disposed")
        _engine = None
        _async_session_maker = None


async def get_pool_status() -> dict:
    """Get current connection pool status"""
    engine = get_engine()
    pool = engine.pool
    
    return {
        "size": pool.size(),
        "checked_in": pool.checkedin(),
        "checked_out": pool.checkedout(),
        "overflow": pool.overflow(),
        "max_overflow": settings.db_max_overflow,
    }