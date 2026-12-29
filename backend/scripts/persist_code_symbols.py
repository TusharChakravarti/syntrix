
import asyncio

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.repository_file import RepositoryFile
from app.models.code_symbol import CodeSymbol
from app.services.code_symbol_service import persist_file_symbols


REPOSITORY_ID = 3
INGESTION_ID = 26
EXPECTED_FILES = 50


async def persist_all_files(run_number: int) -> dict[str, int]:
    totals = {
        "files_processed": 0,
        "classes_created": 0,
        "methods_created": 0,
        "functions_created": 0,
        "total_symbols": 0,
    }

    async with AsyncSessionLocal() as db:
        async with db.begin():
            result = await db.execute(
                select(RepositoryFile)
                .where(RepositoryFile.ingestion_id == INGESTION_ID)
                .order_by(RepositoryFile.id)
            )

            files = result.scalars().all()

            if len(files) != EXPECTED_FILES:
                raise RuntimeError(
                    f"Expected {EXPECTED_FILES} files, found {len(files)}"
                )

            missing_source = [
                file.file_path for file in files
                if file.source_code is None
            ]

            if missing_source:
                raise RuntimeError(
                    f"{len(missing_source)} files have no source code: "
                    f"{missing_source[:5]}"
                )

            print(f"\nPersistence run #{run_number}")
            print(f"Files found: {len(files)}")

            for file in files:
                stats = await persist_file_symbols(db, file)

                totals["files_processed"] += 1

                for key in (
                    "classes_created",
                    "methods_created",
                    "functions_created",
                    "total_symbols",
                ):
                    totals[key] += stats[key]

            # Transaction commits automatically when db.begin() exits.

    return totals


async def verify_database() -> None:
    async with AsyncSessionLocal() as db:
        total_result = await db.execute(
            select(func.count()).select_from(CodeSymbol)
            .join(
                RepositoryFile,
                CodeSymbol.file_id == RepositoryFile.id,
            )
            .where(
              
                RepositoryFile.ingestion_id == INGESTION_ID,
            )
        )

        class_result = await db.execute(
            select(func.count()).select_from(CodeSymbol)
            .join(
                RepositoryFile,
                CodeSymbol.file_id == RepositoryFile.id,
            )
            .where(
              
                RepositoryFile.ingestion_id == INGESTION_ID,
                CodeSymbol.symbol_type == "class",
            )
        )

        method_result = await db.execute(
            select(func.count()).select_from(CodeSymbol)
            .join(
                RepositoryFile,
                CodeSymbol.file_id == RepositoryFile.id,
            )
            .where(
               
                RepositoryFile.ingestion_id == INGESTION_ID,
                CodeSymbol.parent_symbol_id.is_not(None),
            )
        )

        parentless_result = await db.execute(
            select(func.count()).select_from(CodeSymbol)
            .join(
                RepositoryFile,
                CodeSymbol.file_id == RepositoryFile.id,
            )
            .where(
               
                RepositoryFile.ingestion_id == INGESTION_ID,
                CodeSymbol.parent_symbol_id.is_(None),
            )
        )

        print("\nDatabase verification")
        print("---------------------")
        print(f"Total symbols: {total_result.scalar_one()}")
        print(f"Classes: {class_result.scalar_one()}")
        print(f"Methods with parent: {method_result.scalar_one()}")
        print(f"Parentless symbols: {parentless_result.scalar_one()}")


async def main() -> None:
    
        first_run = await persist_all_files(1)

        print("\nFirst run results")
        for key, value in first_run.items():
            print(f"{key}: {value}")

        second_run = await persist_all_files(2)

        print("\nSecond run results (idempotency check)")
        for key, value in second_run.items():
            print(f"{key}: {value}")

        created_again = (
            second_run["classes_created"]
            + second_run["methods_created"]
            + second_run["functions_created"]
        )

        if created_again != 0:
            raise RuntimeError(
                f"Idempotency check failed: {created_again} "
                "symbols were created on the second run."
            )

        print("\nIdempotency check passed.")

        await verify_database()




if __name__ == "__main__":
    asyncio.run(main())
