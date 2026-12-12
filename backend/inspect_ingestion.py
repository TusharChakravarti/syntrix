
import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import RepositoryFile


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile)
            .where(RepositoryFile.ingestion_id == 6)
            .order_by(RepositoryFile.file_path)
        )
        files = result.scalars().all()

    print(f"\nTotal persisted files: {len(files)}")

    languages = Counter(file.language for file in files)
    print("\nLanguages:", dict(languages))

    for file in files[:5]:
        structure = file.structure or {}

        print(f"\n{'=' * 60}")
        print("FILE:", file.file_path)
        print("LANGUAGE:", file.language)
        print("STRUCTURE KEYS:", list(structure.keys()))

        for key in ("functions", "classes", "imports", "exports", "function_calls"):
            entries = structure.get(key, [])
            print(f"{key}: {len(entries)}")

            if entries:
                print("  SAMPLE:", entries[0])

    # Show files containing actual function calls.
    print("\n\nFILES WITH FUNCTION CALLS:")
    for file in files:
        calls = (file.structure or {}).get("function_calls", [])
        if calls:
            print(f"\n{file.file_path}: {len(calls)} calls")
            for call in calls[:2]:
                print(" ", call)


if __name__ == "__main__":
    asyncio.run(main())
