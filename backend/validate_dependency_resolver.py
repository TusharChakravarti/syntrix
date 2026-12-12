
import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import RepositoryFile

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


    print("\n========== EXPORT STRUCTURE INSPECTION ==========")

    files_to_inspect = {
        "backend/src/models/User.js",
        "backend/src/lib/cloudinary.js",
        "backend/src/lib/passport.js",
        "backend/src/routes/auth.route.js",
        "frontend/src/store/useThemeStore.js",
    }

    for repository_file in repository_files:
        if repository_file.file_path not in files_to_inspect:
            continue

        structure = repository_file.structure or {}

        print(f"\nFILE: {repository_file.file_path}")

        print("\nExports:")
        for export in structure.get("exports", []):
            print(export)

        print("\nTop-level functions:")
        for function in structure.get("functions", []):
            print({
                "name": function.get("name"),
                "qualified_name": function.get("qualified_name"),
            })

        print("\nClasses:")
        for cls in structure.get("classes", []):
            print({
                "name": cls.get("name"),
                "qualified_name": cls.get("qualified_name"),
            })


    

    print("\n========== FILE INDEX ==========")
    print(f"Total files: {file_index.total_files}")

    print("\n========== SYMBOL INDEX ==========")
    print(f"Total symbols: {len(symbol_index.symbols)}")
    print(f"Total exports: {len(symbol_index.exports)}")

    print("\n========== IMPORT RESOLVER ==========")
    print(f"Total imports: {len(import_index.resolutions)}")
    print(f"Resolved: {import_index.resolved_count}")
    print(f"Unresolved: {import_index.unresolved_count}")
    print(f"Ambiguous: {import_index.ambiguous_count}")
    print(f"External: {import_index.external_count}")

    print("\nSample resolved imports:")
    for item in [
        r for r in import_index.resolutions
        if r.status == "resolved"
    ][:10]:
        print(
            item.source_file,
            "->",
            item.target_file,
            "|",
            item.imported_name,
            "->",
            item.target_symbol,
        )

    print("\n========== CALL RESOLVER ==========")
    print(f"Total calls: {len(call_index.resolutions)}")
    print(f"Resolved: {call_index.resolved_count}")
    print(f"Unresolved: {call_index.unresolved_count}")
    print(f"Ambiguous: {call_index.ambiguous_count}")
    print(f"External: {call_index.external_count}")

    print("\nSample resolved calls:")
    for item in [
        r for r in call_index.resolutions
        if r.status == "resolved"
    ][:15]:
        print(
            item.source_file,
            "| caller:",
            item.caller_name,
            "| calls:",
            item.function_name,
            "->",
            item.target_file,
            "| target:",
            item.target_symbol,
        )

    # Diagnose unresolved function calls.
    print("\n========== UNRESOLVED CALL DIAGNOSTICS ==========")

    unresolved_calls = [
        r for r in call_index.resolutions
        if r.status == "unresolved"
    ]

    reason_counts = Counter(
        r.reason or "no_reason"
        for r in unresolved_calls
    )

    print("\nUnresolved calls grouped by reason:")
    for reason, count in reason_counts.most_common():
        print(f"{reason}: {count}")

    print("\nSample unresolved calls by reason:")

    shown_reasons = set()

    for item in unresolved_calls:
        reason = item.reason or "no_reason"

        if reason in shown_reasons:
            continue

        shown_reasons.add(reason)

        print(
            "\nReason:", reason,
            "| File:", item.source_file,
            "| Caller:", item.caller_name,
            "| Function:", item.function_name,
            "| Object:", item.object_name,
            "| Expression:", item.expression,
            "| Line:", item.line,
        )

        if len(shown_reasons) >= 15:
            break

    # Diagnose unresolved imports.
    print("\n========== UNRESOLVED IMPORT DIAGNOSTICS ==========")

    unresolved_imports = [
        r for r in import_index.resolutions
        if r.status == "unresolved"
    ]

    import_reason_counts = Counter(
        r.reason or "no_reason"
        for r in unresolved_imports
    )

    for reason, count in import_reason_counts.most_common():
        print(f"{reason}: {count}")

    print("\nSample unresolved imports:")

    for item in unresolved_imports[:20]:
        print(
            item.source_file,
            "| module:", item.module_specifier,
            "| imported:", item.imported_name,
            "| local:", item.local_name,
            "| reason:", item.reason,
        )


if __name__ == "__main__":
    asyncio.run(main())
