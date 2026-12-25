import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import text
from app.db.database import AsyncSessionLocal, engine


async def main():
    async with AsyncSessionLocal() as db:
        for table in ("knowledge_documents", "knowledge_chunks"):
            print(f"\n===== {table.upper()} =====")

            columns = await db.execute(text("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = :table
                ORDER BY ordinal_position
            """), {"table": table})

            print("Columns:")
            for row in columns.fetchall():
                print(" ", row)

        constraints = await db.execute(text("""
            SELECT
                conrelid::regclass::text,
                conname,
                contype,
                pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid IN (
                'knowledge_documents'::regclass,
                'knowledge_chunks'::regclass
            )
            ORDER BY conrelid::regclass::text, conname
        """))

        print("\nConstraints:")
        for row in constraints.fetchall():
            print(" ", row)

        indexes = await db.execute(text("""
            SELECT tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
              AND tablename IN (
                  'knowledge_documents',
                  'knowledge_chunks'
              )
            ORDER BY tablename, indexname
        """))

        print("\nIndexes:")
        for row in indexes.fetchall():
            print(" ", row)

        foreign_keys = await db.execute(text("""
            SELECT
                tc.table_name,
                kcu.column_name,
                ccu.table_name,
                ccu.column_name,
                rc.delete_rule
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.constraint_schema = kcu.constraint_schema
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.constraint_schema = tc.constraint_schema
            JOIN information_schema.referential_constraints rc
              ON rc.constraint_name = tc.constraint_name
             AND rc.constraint_schema = tc.constraint_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_name IN (
                  'knowledge_documents',
                  'knowledge_chunks'
              )
            ORDER BY tc.table_name, kcu.column_name
        """))

        print("\nForeign keys:")
        for row in foreign_keys.fetchall():
            print(" ", row)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
