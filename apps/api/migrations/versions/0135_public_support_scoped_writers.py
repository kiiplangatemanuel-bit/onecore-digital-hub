"""Add narrowly scoped writers for public support RLS inserts.

The API runtime role can create only a verification or staff notification row
for the exact public ticket whose guest hash it presents. Table RLS remains
enabled and forced; these SECURITY DEFINER functions expose no row reads.
"""
from alembic import op

revision = "0135_public_support_scoped_writers"
down_revision = ("0134_merge_support_runtime_grant_heads", "0132_public_support_audit_writer")
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_insert_public_support_verification(
            p_ticket_id integer,
            p_ticket_number varchar,
            p_guest_token_hash varchar,
            p_branch_id varchar,
            p_email varchar,
            p_token_hash varchar,
            p_expires_at timestamptz
        )
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $function$
        DECLARE
            inserted_id integer;
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM public.support_tickets t
                WHERE t.id = p_ticket_id
                  AND t.ticket_number = p_ticket_number
                  AND t.guest_token_hash = p_guest_token_hash
                  AND t.created_by_user_id IS NULL
                  AND t.organization_id IS NULL
                  AND t.branch_id IS NOT DISTINCT FROM p_branch_id
            ) THEN
                RAISE EXCEPTION 'Public support ticket credential mismatch'
                    USING ERRCODE = '42501';
            END IF;

            INSERT INTO public.support_ticket_verifications (
                ticket_id, ticket_number, guest_token_hash, branch_id, email,
                token_hash, expires_at, attempts, last_error, created_at
            ) VALUES (
                p_ticket_id, p_ticket_number, p_guest_token_hash, p_branch_id, lower(p_email),
                p_token_hash, p_expires_at, 0, '', now()
            )
            RETURNING id INTO inserted_id;

            RETURN inserted_id;
        END
        $function$
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_insert_public_support_verification(
            integer, varchar, varchar, varchar, varchar, varchar, timestamptz
        ) OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_insert_public_support_verification(
            integer, varchar, varchar, varchar, varchar, varchar, timestamptz
        ) FROM PUBLIC
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_insert_public_support_notification(
            p_ticket_id integer,
            p_ticket_number varchar,
            p_guest_token_hash varchar,
            p_recipient_user_id integer,
            p_notification_type varchar,
            p_title varchar,
            p_message varchar
        )
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $function$
        DECLARE
            inserted_id integer;
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM public.support_tickets t
                WHERE t.id = p_ticket_id
                  AND t.ticket_number = p_ticket_number
                  AND t.guest_token_hash = p_guest_token_hash
                  AND t.created_by_user_id IS NULL
                  AND t.organization_id IS NULL
                  AND t.branch_id IS NULL
            ) THEN
                RAISE EXCEPTION 'Public support ticket credential mismatch'
                    USING ERRCODE = '42501';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = p_recipient_user_id
                  AND u.is_active = true
                  AND (
                    u.platform_role IN ('root_superadmin', 'platform_admin', 'support_admin')
                    OR EXISTS (
                        SELECT 1 FROM public.support_tickets t
                        WHERE t.id = p_ticket_id
                          AND t.assigned_to_user_id = u.id
                    )
                  )
            ) THEN
                RAISE EXCEPTION 'Support notification recipient is not authorized'
                    USING ERRCODE = '42501';
            END IF;

            INSERT INTO public.support_notifications (
                ticket_id, recipient_user_id, notification_type, title, message, created_at
            ) VALUES (
                p_ticket_id, p_recipient_user_id, left(p_notification_type, 48),
                left(p_title, 180), left(p_message, 1000), now()
            )
            RETURNING id INTO inserted_id;

            RETURN inserted_id;
        END
        $function$
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_insert_public_support_notification(
            integer, varchar, varchar, integer, varchar, varchar, varchar
        ) OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_insert_public_support_notification(
            integer, varchar, varchar, integer, varchar, varchar, varchar
        ) FROM PUBLIC
    """)

    op.execute("""
        DO $grant$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                GRANT EXECUTE ON FUNCTION public.onecore_insert_public_support_verification(
                    integer, varchar, varchar, varchar, varchar, varchar, timestamptz
                ) TO onecore_api;
                GRANT EXECUTE ON FUNCTION public.onecore_insert_public_support_notification(
                    integer, varchar, varchar, integer, varchar, varchar, varchar
                ) TO onecore_api;
            END IF;
        END
        $grant$
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        DROP FUNCTION IF EXISTS public.onecore_insert_public_support_notification(
            integer, varchar, varchar, integer, varchar, varchar, varchar
        )
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS public.onecore_insert_public_support_verification(
            integer, varchar, varchar, varchar, varchar, varchar, timestamptz
        )
    """)
