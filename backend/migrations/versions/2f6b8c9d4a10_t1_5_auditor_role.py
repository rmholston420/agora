"""t1.5 auditor role (ADR-0003): add 'auditor' to agora.protocol_role

Revision ID: 2f6b8c9d4a10
Revises: 748a9690f730
Create Date: 2026-11-20
"""

from typing import Sequence, Union

from alembic import op

revision: str = "2f6b8c9d4a10"
down_revision: Union[str, None] = "748a9690f730"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ADD VALUE on an existing enum type is transaction-safe (no in-transaction
    # default usage) since PG 12.
    op.execute("ALTER TYPE agora.protocol_role ADD VALUE IF NOT EXISTS 'auditor'")


def downgrade() -> None:
    # PostgreSQL cannot DROP a value from an enum type. Downgrading PAST T2.2
    # is only ever exercised on a disposable database (the T1.1 acceptance
    # drop/recreate), where the surviving enum value is irrelevant — the type
    # is dropped with its tables. No-op is the spec-faithful choice here
    # (ADR-0003); in-place downgrade to 748a9690f730 is not supported.
    return
