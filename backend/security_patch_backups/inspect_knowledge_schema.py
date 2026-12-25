import asyncio
import sys
from pathlib import Path

# Ensure the backend project root is importable.
PROJECT_ROOT = Path.cwd()
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text
from app.db.database import AsyncSessionLocal, engine


async def main():
    async with AsyncSessionLocal() as db:
        revision = await db.execute(
            text("SELECT version_num FROM alembic_version")
        )
        print("Alembic revision:", revision.scalar_one_or_none())

        tables = await db.execute(text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """))

        names = {row[0] for row in tables.fetchall()}

        print("\nKnowledge tables:")
        for name in ("knowledge_documents", "knowledge_chunks"):
            print(f"  {name}: {'EXISTS' if name in names else 'MISSING'}")

        for table in ("knowledge_documents", "knowledge_chunks"):
            if table not in names:
                continue

            columns = await db.execute(text("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = :table
                ORDER BY ordinal_position
            """), {"table": table})

            print(f"\n{table} columns:")
            for row in columns.fetchall():
                print(" ", row)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
