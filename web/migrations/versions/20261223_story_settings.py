"""Store Instagram Direct settings per installation."""

import sqlalchemy as sa
from alembic import op

revision = '20261223_story_settings'
down_revision = '20261223_telegram_invites'
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table('story_direct_settings'):
        op.create_table(
            'story_direct_settings',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('recipient', sa.String(30), nullable=False),
            sa.Column('thread_id', sa.String(64), nullable=False),
        )


def downgrade():
    op.drop_table('story_direct_settings')
