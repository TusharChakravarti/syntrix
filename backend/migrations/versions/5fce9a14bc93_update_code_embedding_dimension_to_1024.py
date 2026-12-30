"""update code embedding dimension to 1024

Revision ID: 5fce9a14bc93
Revises: 94773f495121
Create Date: 2026-12-30 17:01:35.463295

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = '5fce9a14bc93'
down_revision: Union[str, Sequence[str], None] = '94773f495121'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "code_embeddings",
        "embedding",
        existing_type=Vector(384),
        type_=Vector(1024),
        existing_nullable=False,
        postgresql_using="embedding::vector(1024)",
    )


def downgrade() -> None:
    op.alter_column(
        "code_embeddings",
        "embedding",
        existing_type=Vector(1024),
        type_=Vector(384),
        existing_nullable=False,
        postgresql_using="embedding::vector(384)",
    )