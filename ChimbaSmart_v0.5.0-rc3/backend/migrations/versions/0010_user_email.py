"""Add user email for password recovery delivery."""
from alembic import op
import sqlalchemy as sa

revision='0010_user_email'
down_revision='0009_qa_waivers'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('users', sa.Column('email', sa.String(length=254), nullable=True))
    op.create_index('ix_users_email', 'users', ['email'], unique=True)

def downgrade():
    op.drop_index('ix_users_email', table_name='users')
    op.drop_column('users', 'email')
