"""Merge workflow notification and SACCO M-Pesa migration branches."""

revision = "0083_merge_workflow_and_sacco_mpesa_heads"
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
