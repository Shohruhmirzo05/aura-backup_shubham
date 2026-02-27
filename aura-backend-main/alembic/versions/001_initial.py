"""Initial schema with all tables and indexes

Revision ID: 001_initial
Revises: 
Create Date: 2026-01-11

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

# revision identifiers, used by Alembic.
revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all tables with indexes"""
    
    # Create users table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('apple_id', sa.String(), nullable=True),
        sa.Column('google_id', sa.String(), nullable=True),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('credits', sa.Integer(), nullable=False, server_default='10'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.create_index('ix_users_apple_id', 'users', ['apple_id'], unique=True)
    op.create_index('ix_users_google_id', 'users', ['google_id'], unique=True)
    op.create_index('ix_users_created_at', 'users', ['created_at'])
    
    # Create jobs table
    op.create_table(
        'jobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('parent_job_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='PENDING'),
        sa.Column('prompt', sa.String(), nullable=True),
        sa.Column('style', sa.String(), nullable=True, server_default='default'),
        sa.Column('input_url', sa.String(), nullable=True),
        sa.Column('output_urls', postgresql.JSON(), nullable=False, server_default='[]'),
        sa.Column('error_message', sa.String(), nullable=True),
        sa.Column('error_category', sa.String(), nullable=True),
        sa.Column('credit_state', sa.String(), nullable=False, server_default='PENDING'),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('timeout_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='2'),
        sa.Column('last_retry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('idempotency_key', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_jobs_user_id', 'jobs', ['user_id'])
    op.create_index('ix_jobs_parent_job_id', 'jobs', ['parent_job_id'])
    op.create_index('ix_jobs_type', 'jobs', ['type'])
    op.create_index('ix_jobs_status', 'jobs', ['status'])
    op.create_index('ix_jobs_timeout_at', 'jobs', ['timeout_at'])
    op.create_index('ix_jobs_idempotency_key', 'jobs', ['idempotency_key'], unique=True)
    op.create_index('ix_jobs_created_at', 'jobs', ['created_at'])
    # Composite indexes
    op.create_index('idx_user_created', 'jobs', ['user_id', 'created_at'])
    op.create_index('idx_user_status_created', 'jobs', ['user_id', 'status', 'created_at'])
    op.create_index('idx_status_timeout', 'jobs', ['status', 'timeout_at'])
    op.create_index('idx_type_status', 'jobs', ['type', 'status'])
    
    # Create credit_transactions table
    op.create_table(
        'credit_transactions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('job_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('balance_after', sa.Integer(), nullable=False),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_credit_transactions_user_id', 'credit_transactions', ['user_id'])
    op.create_index('ix_credit_transactions_job_id', 'credit_transactions', ['job_id'])
    op.create_index('ix_credit_transactions_type', 'credit_transactions', ['type'])
    op.create_index('ix_credit_transactions_created_at', 'credit_transactions', ['created_at'])
    op.create_index('idx_user_created', 'credit_transactions', ['user_id', 'created_at'])
    
    # Create rate_limit_logs table
    op.create_table(
        'rate_limit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('ip_address', sa.String(), nullable=True),
        sa.Column('endpoint', sa.String(), nullable=False),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('request_count', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_rate_limit_logs_user_id', 'rate_limit_logs', ['user_id'])
    op.create_index('ix_rate_limit_logs_ip_address', 'rate_limit_logs', ['ip_address'])
    op.create_index('ix_rate_limit_logs_endpoint', 'rate_limit_logs', ['endpoint'])
    op.create_index('ix_rate_limit_logs_window_start', 'rate_limit_logs', ['window_start'])
    op.create_index('idx_user_endpoint_window', 'rate_limit_logs', ['user_id', 'endpoint', 'window_start'])
    op.create_index('idx_ip_endpoint_window', 'rate_limit_logs', ['ip_address', 'endpoint', 'window_start'])
    op.create_index('idx_created_cleanup', 'rate_limit_logs', ['created_at'])
    
    # Create credit_spending_logs table
    op.create_table(
        'credit_spending_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('credits_spent', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('job_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_credit_spending_logs_user_id', 'credit_spending_logs', ['user_id'])
    op.create_index('ix_credit_spending_logs_date', 'credit_spending_logs', ['date'])
    op.create_index('idx_user_date', 'credit_spending_logs', ['user_id', 'date'])
    op.create_index('idx_created_cleanup', 'credit_spending_logs', ['created_at'])


def downgrade() -> None:
    """Drop all tables"""
    op.drop_table('credit_spending_logs')
    op.drop_table('rate_limit_logs')
    op.drop_table('credit_transactions')
    op.drop_table('jobs')
    op.drop_table('users')
