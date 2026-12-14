
from __future__ import annotations

import asyncio
import sys
from collections import Counter
from pathlib import Path

# Ensure the backend directory is available for app imports.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


# Spring PetClinic ingestion
INGESTION_ID = 11

# Number of examples to display.
SAMPLE_LIMIT = 15


def get_value(obj, key, default=None):
    """Safely read values from dictionaries or objects."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def get_symbol_name(symbol):
    if symbol is None:
        return "<unknown>"

    return (
        get_value(symbol, "qualified_name")
        or get_value(symbol, "name")
        or "<unknown>"
    )


def print_resolution_summary(call_index):
    resolutions = call_index.resolutions
    counts = Counter(item.status for item in resolutions)

    total = len(resolutions)
    resolved = counts.get("resolved", 0)
    external = counts.get("external", 0)
    unresolved = counts.get("unresolved", 0)
    ambiguous = counts.get("ambiguous", 0)

    print("\n" + "=" * 65)
    print("CALL RESOLUTION SUMMARY")
    print("=" * 65)

    print(f"Total calls:       {total}")
    print(f"Resolved internal: {resolved}")
    print(f"External:          {external}")
    print(f"Unresolved:        {unresolved}")
    print(f"Ambiguous:         {ambiguous}")

    if total:
        print("\nPercentages:")
        print(f"Resolved:   {resolved / total * 100:.2f}%")
        print(f"External:   {external / total * 100:.2f}%")
        print(f"Unresolved: {unresolved / total * 100:.2f}%")
        print(f"Ambiguous:  {ambiguous / total * 100:.2f}%")

    print("\nStatus distribution:")
    for status, count in sorted(counts.items()):
        print(f"  {status:<15} {count}")

    print("=" * 65)


def print_unresolved_reasons(call_index):
    unresolved = [
        item
        for item in call_index.resolutions
        if item.status == "unresolved"
    ]

    print("\n" + "=" * 65)
    print("UNRESOLVED CALL REASONS")
    print("=" * 65)

    if not unresolved:
        print("No unresolved calls.")
        return

    reason_counts = Counter(
        item.reason or "no_reason"
        for item in unresolved
    )

    for reason, count in reason_counts.most_common():
        print(f"{reason:<45} {count}")

    print("\nSample unresolved calls:")

    for item in unresolved[:SAMPLE_LIMIT]:
        print("-" * 65)
        print(f"File:       {item.source_file}")
        print(f"Line:       {item.line}")
        print(f"Caller:     {item.caller_name}")
        print(f"Object:     {item.object_name}")
        print(f"Function:   {item.function_name}")
        print(f"Expression: {item.expression}")
        print(f"Reason:     {item.reason}")


def print_ambiguous_calls(call_index):
    ambiguous = [
        item
        for item in call_index.resolutions
        if item.status == "ambiguous"
    ]

    print("\n" + "=" * 65)
    print("AMBIGUOUS CALLS")
    print("=" * 65)

    if not ambiguous:
        print("No ambiguous calls.")
        return

    for item in ambiguous[:SAMPLE_LIMIT]:
        print("-" * 65)
        print(f"File:     {item.source_file}")
        print(f"Line:     {item.line}")
        print(f"Caller:   {item.caller_name}")
        print(f"Object:   {item.object_name}")
        print(f"Function: {item.function_name}")
        print(f"Reason:   {item.reason}")


def print_resolved_samples(call_index):
    resolved = [
        item
        for item in call_index.resolutions
        if item.status == "resolved"
    ]

    print("\n" + "=" * 65)
    print("RESOLVED CALL SAMPLES")
    print("=" * 65)

    if not resolved:
        print("No resolved internal calls.")
        return

    for item in resolved[:SAMPLE_LIMIT]:
        target_name = get_symbol_name(item.target_symbol)

        print("-" * 65)
        print(f"Source file:   {item.source_file}")
        print(f"Line:          {item.line}")
        print(f"Caller:        {item.caller_name}")
        print(f"Call:          {item.expression or item.function_name}")
        print(f"Target file:   {item.target_file}")
        print(f"Target symbol: {target_name}")


async def main():
    print("=" * 65)
    print("DEPENDENCY CALL RESOLUTION VALIDATION")
    print(f"Ingestion ID: {INGESTION_ID}")
    print("=" * 65)

    # ---------------------------------------------------------
    # 1. Load persisted repository files
    # ---------------------------------------------------------

    async with AsyncSessionLocal() as session:
        query = select(RepositoryFile).where(
            RepositoryFile.ingestion_id == INGESTION_ID
        )

        result = await session.execute(query)
        repository_files = result.scalars().all()

    if not repository_files:
        print(
            f"\nNo repository files found for ingestion "
            f"{INGESTION_ID}."
        )
        return

    print(f"\nLoaded repository files: {len(repository_files)}")

    # ---------------------------------------------------------
    # 2. Build file index
    # ---------------------------------------------------------

    print("\n[1/4] Building file index...")

    file_index = build_file_index(repository_files)

    print("File index built successfully.")

    # ---------------------------------------------------------
    # 3. Build symbol index
    # ---------------------------------------------------------

    print("\n[2/4] Building symbol index...")

    symbol_index = build_symbol_index(file_index)

    symbols = get_value(symbol_index, "symbols", []) or []

    print(f"Symbol index built successfully.")
    print(f"Indexed symbols: {len(symbols)}")

    # ---------------------------------------------------------
    # 4. Resolve imports
    # ---------------------------------------------------------

    print("\n[3/4] Resolving imports...")

    import_index = resolve_imports(
        file_index,
        symbol_index,
    )

    import_resolutions = (
        get_value(import_index, "resolutions", []) or []
    )

    import_counts = Counter(
        get_value(item, "status", "unknown")
        for item in import_resolutions
    )

    print(f"Total imports: {len(import_resolutions)}")
    print(f"Resolved:      {import_counts.get('resolved', 0)}")
    print(f"External:      {import_counts.get('external', 0)}")
    print(f"Unresolved:    {import_counts.get('unresolved', 0)}")
    print(f"Ambiguous:     {import_counts.get('ambiguous', 0)}")

    # ---------------------------------------------------------
    # 5. Resolve function and method calls
    # ---------------------------------------------------------

    print("\n[4/4] Resolving function calls...")

    call_index = resolve_calls(
        file_index,
        symbol_index,
        import_index,
    )

    print("Call resolution completed successfully.")

    # ---------------------------------------------------------
    # 6. Print results
    # ---------------------------------------------------------

    print_resolution_summary(call_index)

    print_resolved_samples(call_index)

    print_unresolved_reasons(call_index)

    print_ambiguous_calls(call_index)

    # ---------------------------------------------------------
    # 7. Final validation
    # ---------------------------------------------------------

    print("\n" + "=" * 65)
    print("VALIDATION FINISHED")
    print("=" * 65)

    print(f"Ingestion ID: {INGESTION_ID}")
    print(f"Files:        {len(repository_files)}")
    print(f"Symbols:      {len(symbols)}")
    print(f"Imports:      {len(import_resolutions)}")
    print(f"Calls:        {call_index.total_calls}")
    print(f"Resolved:     {call_index.resolved_count}")
    print(f"External:     {call_index.external_count}")
    print(f"Unresolved:   {call_index.unresolved_count}")
    print(f"Ambiguous:    {call_index.ambiguous_count}")

    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
