"""Add single-use Telegram invitations."""

import sqlalchemy as sa
from alembic import op

revision = '20261223_telegram_invites'
down_revision = '20261122_telegram_username'
branch_labels = None
depends_on = None


def upgrade():
    # Application startup creates missing tables on fresh and existing databases.
    if not sa.inspect(op.get_bind()).has_table('telegram_invite'):
        op.create_table(
            'telegram_invite',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
            sa.Column('expires_at', sa.DateTime(), nullable=False),
            sa.Column('used_at', sa.DateTime()),
            sa.Column('used_by', sa.String(255)),
        )


def downgrade():
    op.drop_table('telegram_invite')
