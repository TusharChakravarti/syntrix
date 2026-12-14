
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
