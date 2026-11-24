"""Link each healthcare appointment to its signed clinical encounter.

Revision ID: 0151_healthcare_appointment_encounter
Revises: 0150_bos_commercial_catalogue
"""
from alembic import op
import sqlalchemy as sa

revision = "0151_healthcare_appointment_encounter"
down_revision = "0150_bos_commercial_catalogue"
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
