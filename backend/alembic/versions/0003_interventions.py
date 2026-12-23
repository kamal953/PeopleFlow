"""Phase 2: interventions

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23

Reshapes the interventions table from migration 0001, which V1 never read or
wrote (it is empty everywhere): the actor may now be HR, the initiative owner
or a manager, with a role and department snapshot; each row names its action;
handoff edits keep both previous values. Check constraints enforce the valid
action-target combinations. Rows are append-only: a trigger rejects UPDATE and
DELETE, as for handoff_events (TRUNCATE still works for the seed and tests).
No earlier migration is edited.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECKS = {
    'actor_role': "actor_role IN ('hr', 'owner', 'manager')",
    'action': "action IN ('note', 'escalate', 'edit_handoff')",
    'escalate_target': "action <> 'escalate' OR blocker_id IS NOT NULL",
    'edit_target': "action <> 'edit_handoff' OR handoff_id IS NOT NULL",
    'previous_values': (
        "CASE WHEN action = 'edit_handoff'"
        " THEN previous_criteria IS NOT NULL AND previous_due_date IS NOT NULL"
        " ELSE previous_criteria IS NULL AND previous_due_date IS NULL END"
    ),
    'note_required': "action = 'edit_handoff' OR length(btrim(coalesce(note, ''))) > 0",
}


def upgrade() -> None:
    """Upgrade schema."""
    # The table has never held rows; refuse to reshape it if it somehow does.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM interventions) THEN
                RAISE EXCEPTION 'interventions is not empty; migration 0003 expects the unused V1 table';
            END IF;
        END
        $$
        """
    )
    op.drop_constraint(op.f('fk_interventions_org_id_hr_user_id_users'), 'interventions', type_='foreignkey')
    op.alter_column('interventions', 'hr_user_id', new_column_name='actor_id')
    op.create_foreign_key(
        op.f('fk_interventions_org_id_actor_id_users'), 'interventions', 'users',
        ['org_id', 'actor_id'], ['org_id', 'id'],
    )
    op.add_column('interventions', sa.Column('actor_role', sa.String(length=20), nullable=False))
    op.add_column('interventions', sa.Column('actor_department_id', sa.BigInteger(), nullable=True))
    op.add_column('interventions', sa.Column('action', sa.String(length=20), nullable=False))
    op.add_column('interventions', sa.Column('previous_criteria', sa.Text(), nullable=True))
    op.add_column('interventions', sa.Column('previous_due_date', sa.Date(), nullable=True))
    op.alter_column('interventions', 'note', existing_type=sa.Text(), nullable=True)
    op.create_foreign_key(
        op.f('fk_interventions_org_id_actor_department_id_departments'), 'interventions', 'departments',
        ['org_id', 'actor_department_id'], ['org_id', 'id'],
    )
    for name, condition in CHECKS.items():
        op.create_check_constraint(op.f(f'ck_interventions_{name}'), 'interventions', condition)
    op.create_index(op.f('ix_interventions_org_id_blocker_id'), 'interventions', ['org_id', 'blocker_id'])
    op.create_index(op.f('ix_interventions_org_id_handoff_id'), 'interventions', ['org_id', 'handoff_id'])

    op.execute(
        """
        CREATE FUNCTION interventions_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'interventions is append-only (% rejected); record a new intervention instead', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER interventions_append_only
        BEFORE UPDATE OR DELETE ON interventions
        FOR EACH ROW EXECUTE FUNCTION interventions_append_only()
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER IF EXISTS interventions_append_only ON interventions")
    op.execute("DROP FUNCTION IF EXISTS interventions_append_only()")
    # Phase 2 rows cannot be represented in the V1 shape.
    op.execute("TRUNCATE interventions")
    op.drop_index(op.f('ix_interventions_org_id_handoff_id'), table_name='interventions')
    op.drop_index(op.f('ix_interventions_org_id_blocker_id'), table_name='interventions')
    for name in CHECKS:
        op.drop_constraint(op.f(f'ck_interventions_{name}'), 'interventions', type_='check')
    op.drop_constraint(
        op.f('fk_interventions_org_id_actor_department_id_departments'), 'interventions', type_='foreignkey'
    )
    op.alter_column('interventions', 'note', existing_type=sa.Text(), nullable=False)
    op.drop_column('interventions', 'previous_due_date')
    op.drop_column('interventions', 'previous_criteria')
    op.drop_column('interventions', 'action')
    op.drop_column('interventions', 'actor_department_id')
    op.drop_column('interventions', 'actor_role')
    op.drop_constraint(op.f('fk_interventions_org_id_actor_id_users'), 'interventions', type_='foreignkey')
    op.alter_column('interventions', 'actor_id', new_column_name='hr_user_id')
    op.create_foreign_key(
        op.f('fk_interventions_org_id_hr_user_id_users'), 'interventions', 'users',
        ['org_id', 'hr_user_id'], ['org_id', 'id'],
    )
