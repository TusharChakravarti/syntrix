
from __future__ import annotations

import argparse
import asyncio
import json

from app.core.database import AsyncSessionLocal
from app.services.embeddings import generate_embeddings_for_ingestion


async def main(ingestion_id: int) -> None:
    async with AsyncSessionLocal() as db:
        stats = await generate_embeddings_for_ingestion(
            db,
            ingestion_id=ingestion_id,
        )

    print("\nEmbedding generation completed:")
    print(json.dumps(stats, indent=4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate Voyage embeddings for a repository ingestion."
    )
    parser.add_argument(
        "ingestion_id",
        type=int,
        help="Repository ingestion ID",
    )

    args = parser.parse_args()
    asyncio.run(main(args.ingestion_id))
