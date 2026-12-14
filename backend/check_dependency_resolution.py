
import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


INGESTION_ID = 16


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






# import asyncio
# import sys
# from collections import Counter
# from pathlib import Path

# # Auto-locate the directory containing `app/`
# _current = Path(__file__).resolve()
# for _parent in [_current.parent, *_current.parents]:
#     if (_parent / "app").is_dir():
#         sys.path.insert(0, str(_parent))
#         break
#     if (_parent / "backend" / "app").is_dir():
#         sys.path.insert(0, str(_parent / "backend"))
#         break

# from sqlalchemy import select

# from app.core.database import AsyncSessionLocal
# from app.models.repository_file import RepositoryFile
# from app.services.dependency_resolver.call_resolver import resolve_calls
# from app.services.dependency_resolver.file_index import build_file_index
# from app.services.dependency_resolver.import_resolver import resolve_imports
# from app.services.dependency_resolver.symbol_index import build_symbol_index

# INGESTION_ID = 12


# async def load_repository_files():
#     async with AsyncSessionLocal() as session:
#         result = await session.execute(
#             select(RepositoryFile).where(
#                 RepositoryFile.ingestion_id == INGESTION_ID
#             )
#         )
#         return result.scalars().all()


# def run_diagnostics(repository_files):
#     file_index = build_file_index(repository_files)
#     symbol_index = build_symbol_index(file_index)
#     import_index = resolve_imports(file_index, symbol_index)
#     call_index = resolve_calls(file_index, symbol_index, import_index)

#     # 1. File languages & extensions
#     lang_counts = Counter(f.language for f in file_index.files_by_path.values())
#     ext_counts = Counter(Path(p).suffix.lower() for p in file_index.files_by_path)
#     print("Languages:", dict(lang_counts))
#     print("Extensions:", dict(ext_counts))

#     # 2. Unresolved import reasons + samples
#     unresolved_imports = [
#         r for r in import_index.resolutions if r.status == "unresolved"
#     ]
#     print("\nUnresolved import reasons:", dict(Counter(r.reason for r in unresolved_imports)))
#     print("\nTop 20 unresolved import specifiers:")
#     for spec, count in Counter(r.module_specifier for r in unresolved_imports).most_common(20):
#         print(f"  {count:4d}  {spec}")

#     # 3. Top 20 unresolved direct call names
#     fn_not_found = [
#         c for c in call_index.resolutions
#         if c.status == "unresolved" and c.reason == "function_definition_not_found"
#     ]
#     print("\nTop 20 function_definition_not_found:")
#     for name, count in Counter(c.function_name for c in fn_not_found).most_common(20):
#         print(f"  {count:4d}  {name}")


# async def main():
#     repository_files = await load_repository_files()
#     run_diagnostics(repository_files)


# if __name__ == "__main__":
#     asyncio.run(main())