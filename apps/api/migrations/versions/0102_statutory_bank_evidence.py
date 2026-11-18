"""Add bank-evidence state to statutory payroll remittances.

Revision ID: 0102_statutory_bank_evidence
Revises: 0101_hr_interview_conflicts
"""
from alembic import op
import sqlalchemy as sa

revision = "0102_statutory_bank_evidence"
down_revision = "0101_hr_interview_conflicts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("payroll_statutory_batches", sa.Column("payment_amount", sa.Numeric(18, 2), nullable=True))
    op.add_column("payroll_statutory_batches", sa.Column("payment_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_statutory_batches", sa.Column("payment_bank_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id"), nullable=True))
    op.add_column("payroll_statutory_batches", sa.Column("payment_mapping_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("payroll_statutory_batches", sa.Column("payment_instruction_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("payroll_statutory_batches", sa.Column("payment_instruction_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_statutory_batches", sa.Column("bank_statement_line_id", sa.Integer(), sa.ForeignKey("accounting_bank_statement_lines.id"), nullable=True))
    op.create_index("uq_payroll_statutory_bank_statement_line", "payroll_statutory_batches", ["bank_statement_line_id"], unique=True)


def downgrade():
    op.drop_index("uq_payroll_statutory_bank_statement_line", table_name="payroll_statutory_batches")
    op.drop_column("payroll_statutory_batches", "bank_statement_line_id")
    op.drop_column("payroll_statutory_batches", "payment_instruction_at")
    op.drop_column("payroll_statutory_batches", "payment_instruction_by")
    op.drop_column("payroll_statutory_batches", "payment_mapping_snapshot")
    op.drop_column("payroll_statutory_batches", "payment_bank_account_id")
    op.drop_column("payroll_statutory_batches", "payment_date")
    op.drop_column("payroll_statutory_batches", "payment_amount")
