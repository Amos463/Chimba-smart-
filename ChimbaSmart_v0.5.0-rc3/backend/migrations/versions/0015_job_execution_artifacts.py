"""Persist reproducible engine input snapshots and validation reports."""
from alembic import op
import sqlalchemy as sa

revision = '0015_job_execution_artifacts'
down_revision = '0014_structure_measurement_provenance'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('jobs', sa.Column('input_snapshot_json', sa.Text(), nullable=True))
    op.add_column('jobs', sa.Column('validation_report_json', sa.Text(), nullable=True))


def downgrade():
    op.drop_column('jobs', 'validation_report_json')
    op.drop_column('jobs', 'input_snapshot_json')
