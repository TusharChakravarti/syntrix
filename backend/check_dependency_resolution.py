
import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


INGESTION_ID = 10


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile).where(
                RepositoryFile.ingestion_id == INGESTION_ID
            )
        )
        files = result.scalars().all()

    print("Persisted files:", len(files))

    file_index = build_file_index(files)
    symbol_index = build_symbol_index(file_index)

    import_index = resolve_imports(file_index, symbol_index)
    call_index = resolve_calls(file_index, symbol_index, import_index)

    print("\n========== INDEX STATISTICS ==========")
    print("Files:", file_index.total_files)
    print("Symbols:", len(symbol_index.symbols))
    print("Exports:", len(symbol_index.exports))

    print("\n========== IMPORT RESOLUTION ==========")
    print("Total imports:", len(import_index.resolutions))
    print("Resolved:", import_index.resolved_count)
    print("Unresolved:", import_index.unresolved_count)
    print("Ambiguous:", import_index.ambiguous_count)
    print("External:", import_index.external_count)

    print("\n========== CALL RESOLUTION ==========")
    print("Total calls:", len(call_index.resolutions))
    print("Resolved:", call_index.resolved_count)
    print("Unresolved:", call_index.unresolved_count)
    print("Ambiguous:", call_index.ambiguous_count)
    print("External:", call_index.external_count)

    reasons = Counter(
        item.reason
        for item in call_index.resolutions
        if item.status == "unresolved"
    )

    print("\n========== UNRESOLVED CALL REASONS ==========")
    for reason, count in reasons.most_common():
        print(f"{reason}: {count}")


if __name__ == "__main__":
    asyncio.run(main())
