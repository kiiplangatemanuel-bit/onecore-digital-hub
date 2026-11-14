"""Allow assignment and overdue reminders in the encrypted email outbox."""
from alembic import op

revision = "0074_workflow_email_notifications"
down_revision = "0073_public_schema_api_lockdown"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.drop_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        type_="check",
    )
    op.create_check_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        "purpose IN ('email_verification', 'password_reset', "
        "'workflow_assignment', 'workflow_escalation')",
    )


def downgrade():
    # Keep the expanded constraint on downgrade: removing the allowed purposes
    # could strand already queued workflow notifications in the durable outbox.
    pass
