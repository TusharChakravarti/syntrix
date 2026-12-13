
import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls

    


INGESTION_ID = 10

TARGET_FILES = {
    "fastapi/requests.py",
    "fastapi/websockets.py",
}


async def main():
    # --------------------------------------------------
    # 1. Load persisted repository files
    # --------------------------------------------------
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile).where(
                RepositoryFile.ingestion_id == INGESTION_ID
            )
        )

        repository_files = result.scalars().all()

    print(f"\nPersisted files: {len(repository_files)}")

    # --------------------------------------------------
    # 2. Build indexes
    # --------------------------------------------------
    file_index = build_file_index(repository_files)
    symbol_index = build_symbol_index(file_index)

    print(f"Indexed files: {file_index.total_files}")
    print(f"Indexed symbols: {len(symbol_index.symbols)}")

    # --------------------------------------------------
    # 3. Resolve imports
    # --------------------------------------------------
    import_index = resolve_imports(
        file_index,
        symbol_index,
    )

    print("\n" + "=" * 70)
    print("EXTERNAL RE-EXPORT CHECK")
    print("=" * 70)

    for resolution in import_index.resolutions:
        if (
            resolution.source_file in TARGET_FILES
            or resolution.reason == "external_reexport"
        ):
            print(
                f"\nSource file:       {resolution.source_file}"
                f"\nModule:            {resolution.module_specifier}"
                f"\nImported name:     {resolution.imported_name}"
                f"\nLocal name:        {resolution.local_name}"
                f"\nModule file:       {resolution.module_file}"
                f"\nTarget file:       {resolution.target_file}"
                f"\nTarget symbol:     {resolution.target_symbol}"
                f"\nStatus:            {resolution.status}"
                f"\nReason:            {resolution.reason}"
            )



    external_reexports = [
        r for r in import_index.resolutions
        if r.reason == "external_reexport"
    ]

    print("\n========== EXTERNAL RE-EXPORT AUDIT ==========")
    from collections import Counter
    # Group repeated imports so the output stays readable.
    groups = Counter(
        (
            r.module_file,
            r.module_specifier,
            r.imported_name,
        )
        for r in external_reexports
    )

    for (module_file, module_specifier, imported_name), count in sorted(groups.items()):
        print(
            f"{module_file} | "
            f"{module_specifier} | "
            f"{imported_name} | "
            f"Occurrences: {count}"
        )

    print("\nTotal external re-export resolutions:", len(external_reexports))
    print("Distinct external re-export groups:", len(groups))


    # Inspect the actual imports in suspicious provider modules.
    print("\n========== PROVIDER MODULE INSPECTION ==========")

    target_modules = {
        "fastapi/__init__.py",
        "fastapi/middleware/__init__.py",
        "fastapi/testclient.py",
    }

    for file in repository_files:
        if file.file_path not in target_modules:
            continue

        print(f"\nFILE: {file.file_path}")

        for item in (file.structure or {}).get("imports", []):
            print(item)

    
    
    # --------------------------------------------------
    # 4. Import statistics
    # --------------------------------------------------
    from collections import Counter

    print("\n" + "=" * 70)
    print("IMPORT RESOLUTION STATISTICS")
    print("=" * 70)

    import_counts = Counter(
        resolution.status
        for resolution in import_index.resolutions
    )

    print("Total imports:", len(import_index.resolutions))
    print("Resolved:", import_counts["resolved"])
    print("Unresolved:", import_counts["unresolved"])
    print("Ambiguous:", import_counts["ambiguous"])
    print("External:", import_counts["external"])

    # --------------------------------------------------
    # 5. Resolve calls
    # --------------------------------------------------
    call_index = resolve_calls(
        file_index,
        symbol_index,
        import_index,
    )

    print("\n" + "=" * 70)
    print("CALL RESOLUTION STATISTICS")
    print("=" * 70)

    call_counts = Counter(
        resolution.status
        for resolution in call_index.resolutions
    )

    print("Total calls:", len(call_index.resolutions))
    print("Resolved:", call_counts["resolved"])
    print("Unresolved:", call_counts["unresolved"])
    print("Ambiguous:", call_counts["ambiguous"])
    print("External:", call_counts["external"])

    # --------------------------------------------------
    # 6. Unresolved call reasons
    # --------------------------------------------------
    print("\n" + "=" * 70)
    print("UNRESOLVED CALL REASONS")
    print("=" * 70)

    reasons = Counter(
        resolution.reason or "unknown"
        for resolution in call_index.resolutions
        if resolution.status == "unresolved"
    )

    for reason, count in reasons.most_common():
        print(f"{reason}: {count}")


 

if __name__ == "__main__":
    asyncio.run(main())
