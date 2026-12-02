"""Add auditable QA/QC metadata to downhole assay intervals."""
from alembic import op
import sqlalchemy as sa

revision = '0013_downhole_assay_qaqc'
down_revision = '0012_geological_data_extension'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('intervals', sa.Column('qa_role', sa.String(length=20), nullable=False, server_default='primary'))
    op.add_column('intervals', sa.Column('batch_id', sa.String(length=100), nullable=True))
    op.add_column('intervals', sa.Column('detection_limit', sa.Float(), nullable=True))
    op.add_column('intervals', sa.Column('below_detection', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('intervals', sa.Column('certified_value', sa.Float(), nullable=True))
    op.add_column('intervals', sa.Column('tolerance_pct', sa.Float(), nullable=False, server_default='10.0'))
    op.add_column('intervals', sa.Column('duplicate_of_interval_uuid', sa.String(length=36), nullable=True))


def downgrade():
    op.drop_column('intervals', 'duplicate_of_interval_uuid')
    op.drop_column('intervals', 'tolerance_pct')
    op.drop_column('intervals', 'certified_value')
    op.drop_column('intervals', 'below_detection')
    op.drop_column('intervals', 'detection_limit')
    op.drop_column('intervals', 'batch_id')
    op.drop_column('intervals', 'qa_role')
