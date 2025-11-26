"""
Database Reset Script
Drops all tables and recreates them with the current schema
"""
import asyncio
from core.db import drop_db, init_db
from utils.logger import get_logger

logger = get_logger(__name__)

async def reset_database():
    """Drop and recreate all database tables"""
    try:
        logger.info("Dropping all tables...")
        await drop_db()
        logger.info("Tables dropped successfully")
        
        logger.info("Creating tables with new schema...")
        await init_db()
        logger.info("Tables created successfully")
        
        print("\n✅ Database reset complete!")
        print("All tables have been recreated with the latest schema.")
        
    except Exception as e:
        logger.error("Database reset failed", error=str(e))
        print(f"\n❌ Error: {e}")

if __name__ == "__main__":
    print("=" * 60)
    print("⚠️  DATABASE RESET")
    print("=" * 60)
    print("\nThis will DELETE ALL DATA and recreate the tables.")
    print("Make sure you have a backup if needed.")
    print()
    
    confirm = input("Type 'yes' to continue: ")
    if confirm.lower() == 'yes':
        asyncio.run(reset_database())
    else:
        print("Reset cancelled.")
