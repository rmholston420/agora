"""T3.4: allow 'objection' as an assessment target type (spec §7.63, §14)

Revision ID: b7c9d2e4f6a8
Revises: 2f6b8c9d4a10
Create Date: 2026-11-20
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b7c9d2e4f6a8"
down_revision: Union[str, None] = "2f6b8c9d4a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The T1.1 check constraint predates the objection-assessment rule in
    # spec §7.63 ("objection `upheld`, `dismissed`") and the §14 permission
    # matrix ("Assess/dispose objection → Auditor"). The T1.2 Assess action
    # schema already admits target_type 'objection'; the DB constraint was
    # the outlier. Replaced (not extended) for an atomic swap.
    op.execute(
        "ALTER TABLE agora.assessments DROP CONSTRAINT ck_assessment_target_type"
    )
    op.execute(
        "ALTER TABLE agora.assessments ADD CONSTRAINT ck_assessment_target_type "
        "CHECK (target_type IN ('claim', 'evidence', 'synthesis', 'objection'))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE agora.assessments DROP CONSTRAINT ck_assessment_target_type"
    )
    op.execute(
        "ALTER TABLE agora.assessments ADD CONSTRAINT ck_assessment_target_type "
        "CHECK (target_type IN ('claim', 'evidence', 'synthesis'))"
    )
