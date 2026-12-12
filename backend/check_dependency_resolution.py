
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


INGESTION_ID = 6


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile).where(
                RepositoryFile.ingestion_id == INGESTION_ID
            )
        )
        repository_files = result.scalars().all()

    print(f"\nPersisted files: {len(repository_files)}")

    file_index = build_file_index(repository_files)
    symbol_index = build_symbol_index(file_index)

    import_index = resolve_imports(file_index, symbol_index)

    call_index = resolve_calls(
        file_index,
        symbol_index,
        import_index,
    )

    print("\n========== INDEX STATISTICS ==========")
    print(f"Files: {file_index.total_files}")
    print(f"Symbols: {symbol_index.total_symbols}")
    print(f"Exports: {symbol_index.total_exports}")

    print("\n========== IMPORT RESOLUTION ==========")
    print(f"Total imports: {import_index.total_imports}")
    print(f"Resolved: {import_index.resolved_count}")
    print(f"Unresolved: {import_index.unresolved_count}")
    print(f"Ambiguous: {import_index.ambiguous_count}")
    print(f"External: {import_index.external_count}")

    print("\nUnresolved import reasons:")
    import_reasons = {}

    for item in import_index.resolutions:
        if item.status == "unresolved":
            reason = item.reason or "unknown"
            import_reasons[reason] = import_reasons.get(reason, 0) + 1

    for reason, count in sorted(import_reasons.items()):
        print(f"  {reason}: {count}")

    print("\n========== CALL RESOLUTION ==========")
    print(f"Total calls: {len(call_index.resolutions)}")
    print(f"Resolved: {call_index.resolved_count}")
    print(f"Unresolved: {call_index.unresolved_count}")
    print(f"Ambiguous: {call_index.ambiguous_count}")
    print(f"External: {call_index.external_count}")

    print("\nUnresolved call reasons:")
    call_reasons = {}

    for item in call_index.resolutions:
        if item.status == "unresolved":
            reason = item.reason or "unknown"
            call_reasons[reason] = call_reasons.get(reason, 0) + 1

    for reason, count in sorted(call_reasons.items()):
        print(f"  {reason}: {count}")

    print("\n========== IMPORTANT IMPORT CHECKS ==========")

    checks = [
        ("User", "backend/src/models/User.js"),
        ("useThemeStore", "frontend/src/store/useThemeStore.js"),
    ]

    for local_name, expected_file in checks:
        matches = [
            item
            for item in import_index.resolutions
            if item.local_name == local_name
        ]

        print(f"\n{local_name}:")
        if not matches:
            print("  No matching import found")
            continue

        for item in matches:
            print(f"  Source: {item.source_file}")
            print(f"  Status: {item.status}")
            print(f"  Module file: {item.module_file}")
            print(f"  Target file: {item.target_file}")
            print(f"  Expected file: {expected_file}")
            print(f"  Target symbol: {item.target_symbol}")
            print(f"  Reason: {item.reason}")

    print("\n========== CSS IMPORT CHECK ==========")

    for item in import_index.resolutions:
        if item.module_specifier.endswith(".css"):
            print(f"Source: {item.source_file}")
            print(f"Module: {item.module_specifier}")
            print(f"Status: {item.status}")
            print(f"Reason: {item.reason}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
