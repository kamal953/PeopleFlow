"""Phase 1: initiative templates

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22

Adds the four template tables and two nullable columns on V1 tables
(initiatives.template_version_id, tasks.template_task_id). Template rows are
immutable: a trigger rejects UPDATE and DELETE, as for handoff_events
(TRUNCATE, used only by the seed reset and tests, is not affected).
No V1 column, rule or migration changes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEMPLATE_TABLES = (
    'initiative_templates',
    'template_versions',
    'template_tasks',
    'template_dependencies',
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('initiative_templates',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('org_id', sa.BigInteger(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('length(btrim(name)) > 0', name=op.f('ck_initiative_templates_name_not_empty')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_initiative_templates_org_id_organizations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_initiative_templates')),
    sa.UniqueConstraint('org_id', 'id', name=op.f('uq_initiative_templates_org_id_id')),
    sa.UniqueConstraint('org_id', 'name', name=op.f('uq_initiative_templates_org_id_name'))
    )
    op.create_table('template_versions',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('org_id', sa.BigInteger(), nullable=False),
    sa.Column('template_id', sa.BigInteger(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('version >= 1', name=op.f('ck_template_versions_version_positive')),
    sa.ForeignKeyConstraint(['org_id', 'template_id'], ['initiative_templates.org_id', 'initiative_templates.id'], name=op.f('fk_template_versions_org_id_template_id_initiative_templates')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_template_versions_org_id_organizations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_template_versions')),
    sa.UniqueConstraint('org_id', 'id', name=op.f('uq_template_versions_org_id_id')),
    sa.UniqueConstraint('org_id', 'template_id', 'version', name=op.f('uq_template_versions_org_id_template_id_version'))
    )
    op.create_table('template_tasks',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('org_id', sa.BigInteger(), nullable=False),
    sa.Column('version_id', sa.BigInteger(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('department_role', sa.String(length=200), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('due_offset_days', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('position >= 1', name=op.f('ck_template_tasks_position_positive')),
    sa.CheckConstraint('due_offset_days >= 0', name=op.f('ck_template_tasks_offset_not_negative')),
    sa.CheckConstraint('length(btrim(department_role)) > 0', name=op.f('ck_template_tasks_role_not_empty')),
    sa.CheckConstraint('length(btrim(title)) > 0', name=op.f('ck_template_tasks_title_not_empty')),
    sa.ForeignKeyConstraint(['org_id', 'version_id'], ['template_versions.org_id', 'template_versions.id'], name=op.f('fk_template_tasks_org_id_version_id_template_versions')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_template_tasks_org_id_organizations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_template_tasks')),
    sa.UniqueConstraint('org_id', 'id', name=op.f('uq_template_tasks_org_id_id')),
    sa.UniqueConstraint('org_id', 'version_id', 'position', name=op.f('uq_template_tasks_org_id_version_id_position')),
    sa.UniqueConstraint('org_id', 'version_id', 'id', name=op.f('uq_template_tasks_org_id_version_id_id'))
    )
    op.create_table('template_dependencies',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('org_id', sa.BigInteger(), nullable=False),
    sa.Column('version_id', sa.BigInteger(), nullable=False),
    sa.Column('predecessor_template_task_id', sa.BigInteger(), nullable=False),
    sa.Column('successor_template_task_id', sa.BigInteger(), nullable=False),
    sa.Column('criteria', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('predecessor_template_task_id <> successor_template_task_id', name=op.f('ck_template_dependencies_not_self')),
    sa.CheckConstraint('length(btrim(criteria)) > 0', name=op.f('ck_template_dependencies_criteria_not_empty')),
    # Both steps belong to the link's own version.
    sa.ForeignKeyConstraint(['org_id', 'version_id', 'predecessor_template_task_id'], ['template_tasks.org_id', 'template_tasks.version_id', 'template_tasks.id'], name=op.f('fk_template_dependencies_predecessor')),
    sa.ForeignKeyConstraint(['org_id', 'version_id', 'successor_template_task_id'], ['template_tasks.org_id', 'template_tasks.version_id', 'template_tasks.id'], name=op.f('fk_template_dependencies_successor')),
    sa.ForeignKeyConstraint(['org_id', 'version_id'], ['template_versions.org_id', 'template_versions.id'], name=op.f('fk_template_dependencies_org_id_version_id_template_versions')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_template_dependencies_org_id_organizations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_template_dependencies')),
    sa.UniqueConstraint('org_id', 'id', name=op.f('uq_template_dependencies_org_id_id')),
    sa.UniqueConstraint('org_id', 'predecessor_template_task_id', 'successor_template_task_id', name=op.f('uq_template_dependencies_pair'))
    )
    op.create_index(op.f('ix_template_dependencies_org_id_version_id'), 'template_dependencies', ['org_id', 'version_id'], unique=False)

    # Nullable links from V1 tables to the template they came from (null for V1 data).
    op.add_column('initiatives', sa.Column('template_version_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f('fk_initiatives_org_id_template_version_id_template_versions'), 'initiatives', 'template_versions', ['org_id', 'template_version_id'], ['org_id', 'id'])
    op.create_index(op.f('ix_initiatives_org_id_template_version_id'), 'initiatives', ['org_id', 'template_version_id'], unique=False)
    op.add_column('tasks', sa.Column('template_task_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f('fk_tasks_org_id_template_task_id_template_tasks'), 'tasks', 'template_tasks', ['org_id', 'template_task_id'], ['org_id', 'id'])
    op.create_index(op.f('ix_tasks_org_id_template_task_id'), 'tasks', ['org_id', 'template_task_id'], unique=False)

    # Template rows are immutable: reject UPDATE and DELETE at the database level.
    op.execute(
        """
        CREATE FUNCTION template_rows_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is immutable (% rejected); publish a new version instead',
                TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    for table in TEMPLATE_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER {table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION template_rows_immutable()
            """
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in TEMPLATE_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS template_rows_immutable()")
    op.drop_index(op.f('ix_tasks_org_id_template_task_id'), table_name='tasks')
    op.drop_constraint(op.f('fk_tasks_org_id_template_task_id_template_tasks'), 'tasks', type_='foreignkey')
    op.drop_column('tasks', 'template_task_id')
    op.drop_index(op.f('ix_initiatives_org_id_template_version_id'), table_name='initiatives')
    op.drop_constraint(op.f('fk_initiatives_org_id_template_version_id_template_versions'), 'initiatives', type_='foreignkey')
    op.drop_column('initiatives', 'template_version_id')
    op.drop_index(op.f('ix_template_dependencies_org_id_version_id'), table_name='template_dependencies')
    op.drop_table('template_dependencies')
    op.drop_table('template_tasks')
    op.drop_table('template_versions')
    op.drop_table('initiative_templates')
