"""Add GPS, timing and measurement-method provenance to geological structures."""
from alembic import op
import sqlalchemy as sa

revision = '0014_structure_measurement_provenance'
down_revision = '0013_downhole_assay_qaqc'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('geological_structures', sa.Column('gps_accuracy_m', sa.Float(), nullable=True))
    op.add_column('geological_structures', sa.Column('measurement_at_utc', sa.DateTime(timezone=True), nullable=True))
    op.add_column('geological_structures', sa.Column('measurement_method', sa.String(length=80), nullable=True))


def downgrade():
    op.drop_column('geological_structures', 'measurement_method')
    op.drop_column('geological_structures', 'measurement_at_utc')
    op.drop_column('geological_structures', 'gps_accuracy_m')
