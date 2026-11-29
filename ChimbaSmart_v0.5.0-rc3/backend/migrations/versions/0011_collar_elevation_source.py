"""Record provenance of drillhole collar elevation values."""
from alembic import op
import sqlalchemy as sa
revision='0011_collar_elevation_source'
down_revision='0010_user_email'
branch_labels=None
depends_on=None
def upgrade():
    op.add_column('collars', sa.Column('elevation_source', sa.String(length=30), nullable=False, server_default='unknown'))
def downgrade():
    op.drop_column('collars', 'elevation_source')
