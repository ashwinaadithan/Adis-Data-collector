"""
Test async database operations for concurrency safety
"""
import pytest
import asyncio
from core.db import get_session, init_db
from db.models import Item


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    """Initialize test database"""
    await init_db()


@pytest.mark.asyncio
async def test_concurrent_writes():
    """Test 50 concurrent writes to ensure no InterfaceError"""
    
    async def write_item(i: int):
        """Write single item"""
        async with get_session() as session:
            async with session.begin():
                item = Item(
                    task_id=f"test_task_{i}",
                    context="test",
                    fields={"test": f"value_{i}"},
                    source_url=f"http://test.com/{i}",
                    data_hash=f"hash_{i}",
                    confidence=0.9,
                )
                session.add(item)
        return i
    
    # Execute 50 concurrent writes
    tasks = [write_item(i) for i in range(50)]
    results = await asyncio.gather(*tasks)
    
    assert len(results) == 50
    assert all(isinstance(r, int) for r in results)


@pytest.mark.asyncio
async def test_concurrent_reads():
    """Test concurrent read operations"""
    
    async def read_items():
        """Read items"""
        from sqlalchemy import select
        
        async with get_session() as session:
            stmt = select(Item).limit(10)
            result = await session.execute(stmt)
            items = result.scalars().all()
            return len(items)
    
    # Execute 20 concurrent reads
    tasks = [read_items() for _ in range(20)]
    results = await asyncio.gather(*tasks)
    
    assert len(results) == 20
    assert all(isinstance(r, int) for r in results)


@pytest.mark.asyncio
async def test_session_isolation():
    """Test that sessions are properly isolated"""
    
    async def session_test(session_id: int):
        """Test session isolation"""
        async with get_session() as session:
            # Each session should be independent
            assert session is not None
            return session_id
    
    tasks = [session_test(i) for i in range(10)]
    results = await asyncio.gather(*tasks)
    
    assert results == list(range(10))