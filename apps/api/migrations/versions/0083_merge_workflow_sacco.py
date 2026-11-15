"""Merge the workflow notification and M-Pesa payment migration heads.

This is a graph-only merge. Both parent migrations are applied before this
revision; no schema operations are required here.
"""
revision = "0083_merge_workflow_sacco"
down_revision = (
    "0081_workflow_multichannel_delivery",
    "0082_sacco_mpesa_loan_intents",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
