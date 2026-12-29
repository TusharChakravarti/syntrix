
import asyncio

from app.core.database import AsyncSessionLocal
from app.services.code_chunk_service import (
    persist_ingestion_chunks,
)

async def main() -> None:
    async with AsyncSessionLocal() as db:
        try:
            result = await persist_ingestion_chunks(
                db=db,
                ingestion_id=26,
            )

            await db.commit()

            print("\nCode chunking completed successfully")

            for key, value in result.items():
                print(f"{key:22}: {value}")

        except Exception:
            await db.rollback()
            raise

if __name__ == "__main__":
    asyncio.run(main())