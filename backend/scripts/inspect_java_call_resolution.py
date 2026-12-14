
# import asyncio
# from collections import defaultdict

# from sqlalchemy import select

# from app.core.database import AsyncSessionLocal
# from app.models.repository_file import RepositoryFile

# from app.services.dependency_resolver.file_index import build_file_index
# from app.services.dependency_resolver.symbol_index import build_symbol_index
# from app.services.dependency_resolver.import_resolver import resolve_imports
# from app.services.dependency_resolver.call_resolver import resolve_calls


# INGESTION_ID = 11
# MAX_UNKNOWN_CALLS = 50


# async def load_repository_files():
#     async with AsyncSessionLocal() as session:
#         result = await session.execute(
#             select(RepositoryFile).where(
#                 RepositoryFile.ingestion_id == INGESTION_ID
#             )
#         )
#         return result.scalars().all()


# def get_value(value, key, default=None):
#     if isinstance(value, dict):
#         return value.get(key, default)
#     return getattr(value, key, default)


# def main_analysis(repository_files):
#     file_index = build_file_index(repository_files)
#     symbol_index = build_symbol_index(file_index)
#     import_index = resolve_imports(file_index, symbol_index)
#     call_index = resolve_calls(file_index, symbol_index, import_index)

#     files_by_path = get_value(file_index, "files_by_path", {})

#     java_files = {
#         path: indexed_file
#         for path, indexed_file in files_by_path.items()
#         if get_value(indexed_file, "language") == "java"
#         or path.endswith(".java")
#     }

#     print("=" * 90)
#     print("JAVA CALL RESOLUTION INSPECTION")
#     print("=" * 90)

#     print(f"Java files: {len(java_files)}")
#     print(f"Total calls: {call_index.total_calls}")
#     print(f"Resolved: {call_index.resolved_count}")
#     print(f"Unresolved: {call_index.unresolved_count}")
#     print(f"Ambiguous: {call_index.ambiguous_count}")
#     print(f"External: {call_index.external_count}")

#     java_resolutions = [
#         resolution
#         for resolution in call_index.resolutions
#         if resolution.source_file in java_files
#     ]

#     reason_counts = defaultdict(int)

#     for resolution in java_resolutions:
#         if resolution.status == "unresolved":
#             reason_counts[resolution.reason] += 1

#     print("\n" + "=" * 90)
#     print("JAVA UNRESOLVED REASONS")
#     print("=" * 90)

#     for reason, count in sorted(
#         reason_counts.items(),
#         key=lambda item: item[1],
#         reverse=True,
#     ):
#         print(f"{reason}: {count}")

#     # ---------------------------------------------------------
#     # Show unresolved receiver calls with original Tree-sitter
#     # records and available source-file symbols/imports.
#     # ---------------------------------------------------------

#     print("\n" + "=" * 90)
#     print("UNKNOWN METHOD RECEIVER DETAILS")
#     print("=" * 90)

#     displayed = 0

#     for file_path, indexed_file in java_files.items():
#         structure = get_value(indexed_file, "structure", {}) or {}

#         if hasattr(structure, "model_dump"):
#             structure = structure.model_dump(
#                 mode="json",
#                 exclude_none=True,
#             )

#         raw_calls = structure.get("function_calls", []) or []
#         file_resolutions = call_index.find_from_file(file_path)

#         # Resolutions preserve the original call order within each file.
#         for raw_call, resolution in zip(raw_calls, file_resolutions):
#             if (
#                 resolution.status != "unresolved"
#                 or resolution.reason != "unknown_method_receiver"
#             ):
#                 continue

#             print("\n" + "-" * 90)
#             print(f"FILE: {file_path}")
#             print(f"LINE: {resolution.line}")
#             print(f"CALLER: {resolution.caller_name}")
#             print(f"RECEIVER: {resolution.object_name}")
#             print(f"FUNCTION: {resolution.function_name}")
#             print(f"EXPRESSION: {resolution.expression}")

#             print("\nRAW TREE-SITTER CALL:")
#             print(raw_call)

#             print("\nAVAILABLE SYMBOLS IN THIS FILE:")

#             symbols = symbol_index.find_in_file(file_path)

#             for symbol in symbols:
#                 print(
#                     f"  {get_value(symbol, 'kind')} | "
#                     f"{get_value(symbol, 'qualified_name')} | "
#                     f"parent={get_value(symbol, 'parent_qualified_name')}"
#                 )

#             print("\nIMPORT RESOLUTIONS:")

#             for binding in import_index.find_from_file(file_path):
#                 print(
#                     f"  {get_value(binding, 'local_name')} | "
#                     f"{get_value(binding, 'imported_name')} | "
#                     f"{get_value(binding, 'module_specifier')} | "
#                     f"{get_value(binding, 'target_file')} | "
#                     f"{get_value(binding, 'status')}"
#                 )

#             displayed += 1

#             if displayed >= MAX_UNKNOWN_CALLS:
#                 break

#         if displayed >= MAX_UNKNOWN_CALLS:
#             break

#     print("\n" + "=" * 90)
#     print(f"Displayed unknown receiver calls: {displayed}")
#     print("=" * 90)

#     # ---------------------------------------------------------
#     # Show Java class structure for understanding available
#     # declaration/type information.
#     # ---------------------------------------------------------

#     print("\n" + "=" * 90)
#     print("JAVA CLASS STRUCTURE SAMPLES")
#     print("=" * 90)

#     displayed_classes = 0

#     for file_path, indexed_file in java_files.items():
#         structure = get_value(indexed_file, "structure", {}) or {}

#         if hasattr(structure, "model_dump"):
#             structure = structure.model_dump(
#                 mode="json",
#                 exclude_none=True,
#             )

#         for cls in structure.get("classes", []) or []:
#             print(f"\nFILE: {file_path}")
#             print("CLASS:")
#             print(cls)

#             displayed_classes += 1

#             if displayed_classes >= 10:
#                 break

#         if displayed_classes >= 10:
#             break

#     print("\nInspection completed.")


# async def main():
#     repository_files = await load_repository_files()
#     main_analysis(repository_files)


# if __name__ == "__main__":
#     asyncio.run(main())




import asyncio
from collections import Counter

from sqlalchemy import select

from app.api.deps import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


INGESTION_ID = 11
MAX_EXAMPLES = 200


def get_value(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def print_call(title, call):
    print(f"\n[{title}]")
    print(f"  Function:  {get_value(call, 'function_name')}")
    print(f"  Receiver:  {get_value(call, 'object_name')}")
    print(f"  Expression:{get_value(call, 'expression')}")
    print(f"  Caller:    {get_value(call, 'caller')}")
    print(f"  Line:      {get_value(call, 'line')}")
    print(f"  Status:    {get_value(call, 'status')}")
    print(f"  Reason:    {get_value(call, 'reason')}")
    print(f"  Target:    {get_value(call, 'target_file')}")


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(RepositoryFile).where(
                RepositoryFile.ingestion_id == INGESTION_ID
            )
        )
        rows = result.scalars().all()

    files = [
        {
            "file_path": row.file_path,
            "language": row.language,
            "structure": row.structure,
        }
        for row in rows
    ]

    java_files = [
        item for item in files
        if (
            str(item.get("language", "")).lower() == "java"
            or item.get("file_path", "").endswith(".java")
        )
    ]

    print("=" * 80)
    print("JAVA CALL DATA INSPECTION")
    print("=" * 80)
    print(f"Ingestion ID: {INGESTION_ID}")
    print(f"Repository files: {len(files)}")
    print(f"Java files: {len(java_files)}")

    file_index = build_file_index(files)
    symbol_index = build_symbol_index(file_index)
    import_index = resolve_imports(file_index, symbol_index)
    call_index = resolve_calls(
        file_index,
        symbol_index,
        import_index,
    )

    java_paths = {item["file_path"] for item in java_files}

    java_calls = [
        call
        for path in java_paths
        for call in call_index.find_from_file(path)
    ]

    print(f"\nJava calls: {len(java_calls)}")

    status_counts = Counter(
        get_value(call, "status", "unknown")
        for call in java_calls
    )

    print("\nSTATUS COUNTS")
    print("-" * 80)
    for status, count in status_counts.most_common():
        print(f"{status}: {count}")

    unresolved = [
        call for call in java_calls
        if get_value(call, "status") == "unresolved"
    ]

    reason_counts = Counter(
        get_value(call, "reason", "unknown")
        for call in unresolved
    )

    print("\nUNRESOLVED REASONS")
    print("-" * 80)
    for reason, count in reason_counts.most_common():
        print(f"{reason}: {count}")

    for reason in (
        "function_definition_not_found",
        "unknown_method_receiver",
    ):
        matches = [
            call for call in unresolved
            if get_value(call, "reason") == reason
        ]

        print(f"\n{'=' * 80}")
        print(f"{reason.upper()} — {len(matches)} calls")
        print("=" * 80)

        for call in matches[:MAX_EXAMPLES]:
            source_file = get_value(call, "source_file")
            print(f"\nFile: {source_file}")
            print_call(reason, call)

    ambiguous = [
        call for call in java_calls
        if get_value(call, "status") == "ambiguous"
    ]

    print(f"\n{'=' * 80}")
    print(f"AMBIGUOUS CALLS — {len(ambiguous)}")
    print("=" * 80)

    for call in ambiguous[:MAX_EXAMPLES]:
        print(f"\nFile: {get_value(call, 'source_file')}")
        print_call("AMBIGUOUS", call)

    print(f"\n{'=' * 80}")
    print("JAVA EXTRACTED CALLS — CHAINED RECEIVERS")
    print("=" * 80)

    chain_count = 0

    for item in java_files:
        structure = item.get("structure") or {}

        for call in structure.get("function_calls", []):
            receiver = call.get("object")
            expression = call.get("expression", "")

            if receiver and ("(" in str(receiver) or "." in str(receiver)):
                chain_count += 1
                print(f"\nFile: {item['file_path']}")
                print(f"Function: {call.get('function')}")
                print(f"Receiver: {receiver}")
                print(f"Expression: {expression}")
                print(f"Caller: {call.get('caller')}")
                print(f"Line: {call.get('line')}")
                print(f"Metadata: {call.get('metadata')}")

    print(f"\nTotal chained/member receiver expressions: {chain_count}")

    print(f"\n{'=' * 80}")
    print("JAVA METHOD SIGNATURES")
    print("=" * 80)

    for item in java_files:
        structure = item.get("structure") or {}

        for cls in structure.get("classes", []):
            class_name = cls.get("qualified_name") or cls.get("name")

            for method in cls.get("methods", []):
                params = method.get("parameters", [])
                parameter_types = [
                    param.get("annotation", "?")
                    for param in params
                ]

                metadata = method.get("metadata") or {}

                print(
                    f"{item['file_path']} | "
                    f"{class_name}.{method.get('name')}("
                    f"{', '.join(parameter_types)}) "
                    f"-> {metadata.get('return_type')}"
                )

    print("\nInspection complete.")


if __name__ == "__main__":
    asyncio.run(main())
