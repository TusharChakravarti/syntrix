
import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import (
    resolve_imports,
    _build_java_package_map,
)


INGESTION_ID = 11


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile).where(
                RepositoryFile.ingestion_id == INGESTION_ID
            )
        )

        repository_files = result.scalars().all()

    print("=" * 80)
    print("JAVA IMPORT RESOLVER VALIDATION")
    print("=" * 80)

    print(f"\nIngestion ID: {INGESTION_ID}")
    print(f"Persisted files: {len(repository_files)}")

    # ---------------------------------------------------------
    # 1. Build indexes
    # ---------------------------------------------------------

    file_index = build_file_index(repository_files)
    symbol_index = build_symbol_index(file_index)

    print(f"Indexed files: {file_index.total_files}")
    print(f"Indexed symbols: {len(symbol_index.symbols)}")
    print(f"Indexed exports: {len(symbol_index.exports)}")

    # ---------------------------------------------------------
    # 2. Resolve imports
    # ---------------------------------------------------------

    import_index = resolve_imports(file_index, symbol_index)

    resolutions = import_index.resolutions

    status_counts = Counter(
        item.status for item in resolutions
    )

    print("\n" + "=" * 80)
    print("IMPORT RESOLUTION SUMMARY")
    print("=" * 80)

    print(f"Total imports: {len(resolutions)}")
    print(f"Resolved: {status_counts.get('resolved', 0)}")
    print(f"Unresolved: {status_counts.get('unresolved', 0)}")
    print(f"Ambiguous: {status_counts.get('ambiguous', 0)}")
    print(f"External: {status_counts.get('external', 0)}")

    # ---------------------------------------------------------
    # 3. Resolved imports
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("RESOLVED IMPORTS")
    print("=" * 80)

    resolved = [
        item for item in resolutions
        if item.status == "resolved"
    ]

    for item in resolved:
        target_symbol = (
            item.target_symbol.name
            if item.target_symbol
            else None
        )

        print(
            f"\nSOURCE: {item.source_file}"
            f"\nIMPORT: {item.module_specifier}"
            f"\nTARGET: {item.target_file}"
            f"\nSYMBOL: {target_symbol}"
            f"\nREASON: {item.reason}"
        )

    # ---------------------------------------------------------
    # 4. Unresolved imports
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("UNRESOLVED IMPORTS")
    print("=" * 80)

    unresolved = [
        item for item in resolutions
        if item.status == "unresolved"
    ]

    for item in unresolved:
        print(
            f"{item.source_file} | "
            f"{item.module_specifier} | "
            f"REASON: {item.reason}"
        )

    # ---------------------------------------------------------
    # 5. Ambiguous imports
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("AMBIGUOUS IMPORTS")
    print("=" * 80)

    ambiguous = [
        item for item in resolutions
        if item.status == "ambiguous"
    ]

    for item in ambiguous:
        print(
            f"{item.source_file} | "
            f"{item.module_specifier} | "
            f"REASON: {item.reason}"
        )

    # ---------------------------------------------------------
    # 6. External imports
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("EXTERNAL IMPORT SUMMARY")
    print("=" * 80)

    external = [
        item for item in resolutions
        if item.status == "external"
    ]

    external_reasons = Counter(
        item.reason for item in external
    )

    print(f"Total external imports: {len(external)}")
    print("\nExternal reasons:")

    for reason, count in external_reasons.items():
        print(f"{reason}: {count}")

    # ---------------------------------------------------------
    # 7. Java package map
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("JAVA PACKAGE MAP")
    print("=" * 80)

    java_packages = _build_java_package_map(file_index)

    print(f"Total Java packages: {len(java_packages)}")

    for package, paths in sorted(java_packages.items()):
        print(f"\n{package} -> {len(paths)} files")

        for path in sorted(paths):
            print(f"    {path}")

    # ---------------------------------------------------------
    # 8. Final validation
    # ---------------------------------------------------------

    print("\n" + "=" * 80)
    print("FINAL VALIDATION")
    print("=" * 80)

    print(f"Files: {len(repository_files)}")
    print(f"Imports: {len(resolutions)}")
    print(f"Resolved: {len(resolved)}")
    print(f"Unresolved: {len(unresolved)}")
    print(f"Ambiguous: {len(ambiguous)}")
    print(f"External: {len(external)}")
    print(f"Java packages: {len(java_packages)}")

    print("\nValidation script completed.")


if __name__ == "__main__":
    asyncio.run(main())
