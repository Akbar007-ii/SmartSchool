"""preferences, grade history, client errors

Колдонуучунун жеке жөндөөлөрү (бардык түзмөктөрдө), баалардын тарыхы жана
сайттагы каталардын журналы.

Revision ID: a8c4e2f6b1d3
Revises: d1f3a5c7e9b2
Create Date: 2026-11-28 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a8c4e2f6b1d3'
down_revision: Union[str, Sequence[str], None] = 'd1f3a5c7e9b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('preferences', sa.JSON(), nullable=True))

    op.create_table(
        'grade_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('school_id', sa.Integer(), sa.ForeignKey('schools.id'), nullable=False),
        sa.Column('assignment_id', sa.Integer(), sa.ForeignKey('teacher_assignments.id', ondelete='CASCADE'), nullable=False),
        sa.Column('student_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('old_grade', sa.Integer(), nullable=True),
        sa.Column('new_grade', sa.Integer(), nullable=True),
        sa.Column('old_attendance', sa.String(2), nullable=True),
        sa.Column('new_attendance', sa.String(2), nullable=True),
        sa.Column('changed_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_grade_history_id'), 'grade_history', ['id'])
    op.create_index(op.f('ix_grade_history_school_id'), 'grade_history', ['school_id'])
    op.create_index(op.f('ix_grade_history_student_id'), 'grade_history', ['student_id'])
    op.create_index('ix_grade_history_assignment_date', 'grade_history', ['assignment_id', 'date'])

    op.create_table(
        'client_errors',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('message', sa.String(500), nullable=False),
        sa.Column('stack', sa.Text(), nullable=True),
        sa.Column('url', sa.String(500), nullable=True),
        sa.Column('user_agent', sa.String(300), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_client_errors_id'), 'client_errors', ['id'])
    op.create_index(op.f('ix_client_errors_created_at'), 'client_errors', ['created_at'])


def downgrade() -> None:
    op.drop_table('client_errors')
    op.drop_table('grade_history')
    op.drop_column('users', 'preferences')
