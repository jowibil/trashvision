"""add signup consent columns and email verification codes

Revision ID: d2f4a8c61b70
Revises: c3f7a91b2d64
Create Date: 2026-11-30

Sign-up hardening follow-up:

- users.accepted_terms_at / accepted_terms_version: the mobile app already
  required a Terms/Privacy checkbox, but the acceptance was never stored, so
  there was no evidence a user had agreed to anything. Both columns are
  nullable: rows that predate them (and the seeded admin) have no recorded
  consent, and NULL must keep meaning "unknown", not "accepted".

- email_verifications: 6-digit sign-up verification codes, stored hashed
  exactly like password_resets. users.is_verified already existed but was
  never written by registration; it is now set by POST /auth/verify-email.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd2f4a8c61b70'
down_revision: Union[str, Sequence[str], None] = 'c3f7a91b2d64'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('accepted_terms_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'users',
        sa.Column('accepted_terms_version', sa.String(length=16), nullable=True),
    )
    op.create_table(
        'email_verifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(), nullable=True),
        sa.Column('code', sa.String(), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('used', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_email_verifications_id'), 'email_verifications', ['id'], unique=False
    )
    op.create_index(
        op.f('ix_email_verifications_email'),
        'email_verifications',
        ['email'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_email_verifications_email'), table_name='email_verifications')
    op.drop_index(op.f('ix_email_verifications_id'), table_name='email_verifications')
    op.drop_table('email_verifications')
    op.drop_column('users', 'accepted_terms_version')
    op.drop_column('users', 'accepted_terms_at')
