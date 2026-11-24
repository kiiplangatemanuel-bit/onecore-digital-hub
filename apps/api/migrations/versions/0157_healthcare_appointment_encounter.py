"""Link each healthcare appointment to its signed clinical encounter.

Revision ID: 0157_healthcare_appointment_encounter
Revises: 0151_school_fee_mpesa_intents
"""
from alembic import op
import sqlalchemy as sa

revision = "0157_healthcare_appointment_encounter"
down_revision = "0151_school_fee_mpesa_intents"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("healthcare_appointments") as batch:
        batch.add_column(sa.Column(
            "encounter_id",
            sa.Integer(),
            sa.ForeignKey("healthcare_encounters.id", ondelete="RESTRICT"),
            nullable=True,
        ))
        batch.create_unique_constraint(
            "uq_healthcare_appointment_encounter_id", ["encounter_id"]
        )


def downgrade():
    with op.batch_alter_table("healthcare_appointments") as batch:
        batch.drop_constraint(
            "uq_healthcare_appointment_encounter_id", type_="unique"
        )
        batch.drop_column("encounter_id")
