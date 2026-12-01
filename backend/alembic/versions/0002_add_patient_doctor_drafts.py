"""add patient metadata, doctor experience, and drafts table

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26 01:25:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('experience_years', sa.Integer(), server_default='1', nullable=False))

    op.add_column('examinations', sa.Column('medical_record_no', sa.String(length=50), server_default='-', nullable=False))
    op.add_column('examinations', sa.Column('patient_name', sa.String(length=120), server_default='-', nullable=False))
    op.add_column('examinations', sa.Column('birth_date', sa.String(length=10), server_default='2000-01-01', nullable=False))
    op.add_column('examinations', sa.Column('gender', sa.String(length=20), server_default='Laki-Laki', nullable=False))
    op.add_column('examinations', sa.Column('symptoms', sa.Text(), server_default='-', nullable=False))
    op.add_column('examinations', sa.Column('assignment_mode', sa.String(length=20), nullable=True))
    op.add_column('examinations', sa.Column('image_paths', sa.JSON(), nullable=True))

    op.create_table(
        'drafts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column(
            'disease_type',
            postgresql.ENUM('pneumonia', 'bone_cancer', 'brain_tumor', name='diseasetype', create_type=False)
            .with_variant(sa.Enum('pneumonia', 'bone_cancer', 'brain_tumor', name='diseasetype'), 'sqlite'),
            nullable=False,
        ),
        sa.Column('medical_record_no', sa.String(length=50), server_default='', nullable=False),
        sa.Column('patient_name', sa.String(length=120), server_default='', nullable=False),
        sa.Column('birth_day', sa.String(length=2), server_default='', nullable=False),
        sa.Column('birth_month', sa.String(length=2), server_default='', nullable=False),
        sa.Column('birth_year', sa.String(length=4), server_default='', nullable=False),
        sa.Column('gender', sa.String(length=20), nullable=True),
        sa.Column('symptoms', sa.Text(), server_default='', nullable=False),
        sa.Column('files_meta', sa.JSON(), nullable=True),
        sa.Column('saved_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_drafts_created_by'), 'drafts', ['created_by'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_drafts_created_by'), table_name='drafts')
    op.drop_table('drafts')

    op.drop_column('examinations', 'image_paths')
    op.drop_column('examinations', 'assignment_mode')
    op.drop_column('examinations', 'symptoms')
    op.drop_column('examinations', 'gender')
    op.drop_column('examinations', 'birth_date')
    op.drop_column('examinations', 'patient_name')
    op.drop_column('examinations', 'medical_record_no')

    op.drop_column('users', 'experience_years')
