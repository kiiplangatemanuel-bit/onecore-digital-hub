"""Add private OneCore staff conversations, members, messages and mentions."""
from alembic import op
import sqlalchemy as sa

revision = "0188_platform_staff_messaging"
down_revision = "0187_alembic_version_outside_rls"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "platform_conversations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False, server_default=""),
        sa.Column("is_group", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_platform_conversations_created_by_user_id", "platform_conversations", ["created_by_user_id"])
    op.create_table(
        "platform_conversation_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("platform_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("conversation_id", "user_id", name="uq_platform_conversation_member"),
    )
    op.create_index("ix_platform_conversation_members_conversation_id", "platform_conversation_members", ["conversation_id"])
    op.create_index("ix_platform_conversation_members_user_id", "platform_conversation_members", ["user_id"])
    op.create_table(
        "platform_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("platform_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_platform_messages_conversation_id", "platform_messages", ["conversation_id"])
    op.create_index("ix_platform_messages_sender_user_id", "platform_messages", ["sender_user_id"])
    op.create_index("ix_platform_message_conversation_created", "platform_messages", ["conversation_id", "created_at", "id"])
    op.create_table(
        "platform_message_mentions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("platform_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mentioned_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("message_id", "mentioned_user_id", name="uq_platform_message_mention"),
    )
    op.create_index("ix_platform_message_mentions_message_id", "platform_message_mentions", ["message_id"])
    op.create_index("ix_platform_message_mentions_mentioned_user_id", "platform_message_mentions", ["mentioned_user_id"])
    if op.get_bind().dialect.name == "postgresql":
        for table in ("platform_conversations", "platform_messages", "platform_message_mentions"):
            op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        # The helper is owned by the migration/table owner. The membership table
        # intentionally does not FORCE RLS so this narrowly-scoped SECURITY
        # DEFINER lookup can bypass row filtering without exposing rows to API roles.
        op.execute("""
            CREATE FUNCTION public.platform_is_conversation_member(p_conversation_id integer, p_user_id integer)
            RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
            SET search_path = public SET row_security = off
            AS $
              SELECT EXISTS (SELECT 1 FROM platform_conversation_members
                WHERE conversation_id = p_conversation_id AND user_id = p_user_id)
            $
        """)
        op.execute('REVOKE ALL ON FUNCTION public.platform_is_conversation_member(integer, integer) FROM PUBLIC')
        op.execute('GRANT EXECUTE ON FUNCTION public.platform_is_conversation_member(integer, integer) TO onecore_api')
        op.execute('ALTER TABLE "platform_conversation_members" ENABLE ROW LEVEL SECURITY')
        op.execute("""
            CREATE POLICY platform_conversation_read ON platform_conversations FOR SELECT
            USING (created_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
              OR EXISTS (SELECT 1 FROM platform_conversation_members m WHERE m.conversation_id = id
                AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer))
        """)
        op.execute("""
            CREATE POLICY platform_conversation_create ON platform_conversations FOR INSERT
            WITH CHECK (created_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer)
        """)
        op.execute("""
            CREATE POLICY platform_member_read ON platform_conversation_members FOR SELECT
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::integer
              OR public.platform_is_conversation_member(conversation_id,
                NULLIF(current_setting('app.user_id', true), '')::integer))
        """)
        op.execute("""
            CREATE POLICY platform_member_write ON platform_conversation_members FOR INSERT
            WITH CHECK (EXISTS (SELECT 1 FROM platform_conversations c WHERE c.id = conversation_id
              AND c.created_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer))
        """)
        op.execute("""
            CREATE POLICY platform_member_update_read_cursor ON platform_conversation_members FOR UPDATE
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::integer)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::integer)
        """)
        op.execute("""
            CREATE POLICY platform_message_read ON platform_messages FOR SELECT
            USING (EXISTS (SELECT 1 FROM platform_conversation_members m WHERE m.conversation_id = platform_messages.conversation_id
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer))
        """)
        op.execute("""
            CREATE POLICY platform_message_send ON platform_messages FOR INSERT
            WITH CHECK (sender_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND EXISTS (SELECT 1 FROM platform_conversation_members m WHERE m.conversation_id = conversation_id
                AND m.user_id = sender_user_id))
        """)
        op.execute("""
            CREATE POLICY platform_mention_read ON platform_message_mentions FOR SELECT
            USING (EXISTS (SELECT 1 FROM platform_messages msg JOIN platform_conversation_members m
              ON m.conversation_id = msg.conversation_id WHERE msg.id = message_id
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer))
        """)
        op.execute("""
            CREATE POLICY platform_mention_create ON platform_message_mentions FOR INSERT
            WITH CHECK (EXISTS (SELECT 1 FROM platform_messages msg WHERE msg.id = message_id
              AND msg.sender_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND public.platform_is_conversation_member(msg.conversation_id, mentioned_user_id)))
        """)

def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION IF EXISTS public.platform_is_conversation_member(integer, integer)")
    for table in ("platform_message_mentions", "platform_messages", "platform_conversation_members", "platform_conversations"):
        op.drop_table(table)
