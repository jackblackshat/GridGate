"""add queue_snapshots and risk_factors tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

Adds tables for survival analysis and risk modeling:
- queue_snapshots: Historical queue position tracking
- risk_factors: Project-level risk factors
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Queue snapshots for survival analysis
    op.create_table('queue_snapshots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('snapshot_date', sa.Date(), nullable=False),
        sa.Column('queue_position', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=40), nullable=False),
        sa.Column('days_in_queue', sa.Integer(), nullable=False),
        sa.Column('capacity_mw', sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('queue_snapshots', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_queue_snapshots_project_id'), ['project_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_queue_snapshots_snapshot_date'), ['snapshot_date'], unique=False)

    # Risk factors for risk modeling
    op.create_table('risk_factors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('factor_type', sa.String(length=60), nullable=False),
        sa.Column('probability', sa.Float(), nullable=False),
        sa.Column('impact_months', sa.Integer(), nullable=False),
        sa.Column('severity', sa.String(length=20), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('probability >= 0 AND probability <= 1', name='ck_risk_probability_range'),
        sa.CheckConstraint('impact_months >= 0', name='ck_risk_impact_nonneg'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('risk_factors', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_risk_factors_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('risk_factors', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_risk_factors_project_id'))
    op.drop_table('risk_factors')

    with op.batch_alter_table('queue_snapshots', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_queue_snapshots_snapshot_date'))
        batch_op.drop_index(batch_op.f('ix_queue_snapshots_project_id'))
    op.drop_table('queue_snapshots')
