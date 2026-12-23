"""Database schema.

Every table except organizations carries org_id. Each org-scoped table has a
UNIQUE (org_id, id) key so children can reference it with a composite foreign
key (org_id, x_id) -> parent(org_id, id). That makes cross-organization
references impossible at the database level.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _org_id() -> Mapped[int]:
    return mapped_column(BigInteger, ForeignKey("organizations.id"), nullable=False)


def _org_fk(cols: list[str], parent: str) -> ForeignKeyConstraint:
    """Composite FK (org_id, <col>) -> parent(org_id, id)."""
    return ForeignKeyConstraint(["org_id", *cols], [f"{parent}.org_id", f"{parent}.id"])


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = _created_at()


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "name"),
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Globally unique: login happens before the organization is known.
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    department_id: Mapped[int | None] = mapped_column(BigInteger)
    manager_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("role IN ('hr', 'manager', 'employee')", name="role"),
        _org_fk(["department_id"], "departments"),
        _org_fk(["manager_id"], "users"),
        Index(None, "org_id", "manager_id"),
    )


class Initiative(Base):
    __tablename__ = "initiatives"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    success_measure: Mapped[str] = mapped_column(Text, nullable=False)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sponsor_id: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome_note: Mapped[str | None] = mapped_column(Text)
    # Phase 1: the template version this initiative was created from (null otherwise).
    template_version_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("status IN ('active', 'completed')", name="status"),
        _org_fk(["owner_id"], "users"),
        _org_fk(["sponsor_id"], "users"),
        _org_fk(["template_version_id"], "template_versions"),
        Index(None, "org_id", "status"),
        Index(None, "org_id", "template_version_id"),
    )


class InitiativeDepartment(Base):
    __tablename__ = "initiative_departments"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    initiative_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    department_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "initiative_id", "department_id"),
        _org_fk(["initiative_id"], "initiatives"),
        _org_fk(["department_id"], "departments"),
    )


class Participation(Base):
    __tablename__ = "participations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    initiative_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    role_title: Mapped[str] = mapped_column(String(200), nullable=False)
    hours_per_week: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="nominated")
    decline_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "initiative_id", "user_id"),
        CheckConstraint(
            "status IN ('nominated', 'accepted', 'declined', 'completed')", name="status"
        ),
        CheckConstraint("hours_per_week > 0", name="hours_positive"),
        _org_fk(["initiative_id"], "initiatives"),
        _org_fk(["user_id"], "users"),
        Index(None, "org_id", "user_id", "status"),
    )


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    initiative_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    department_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(BigInteger)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="not_started")
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Phase 1: the template step this task came from (null for tasks added later).
    template_task_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'blocked', 'completed')", name="status"
        ),
        _org_fk(["initiative_id"], "initiatives"),
        _org_fk(["department_id"], "departments"),
        _org_fk(["assignee_id"], "users"),
        _org_fk(["template_task_id"], "template_tasks"),
        Index(None, "org_id", "initiative_id", "status"),
        Index(None, "org_id", "assignee_id"),
        Index(None, "org_id", "template_task_id"),
    )


class Dependency(Base):
    __tablename__ = "dependencies"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    predecessor_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    successor_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "predecessor_task_id", "successor_task_id"),
        CheckConstraint("predecessor_task_id <> successor_task_id", name="not_self"),
        _org_fk(["predecessor_task_id"], "tasks"),
        _org_fk(["successor_task_id"], "tasks"),
        Index(None, "org_id", "successor_task_id"),
    )


class Handoff(Base):
    __tablename__ = "handoffs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    dependency_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    giver_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    receiver_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    criteria: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'returned', 'accepted')", name="status"
        ),
        _org_fk(["dependency_id"], "dependencies"),
        _org_fk(["giver_id"], "users"),
        _org_fk(["receiver_id"], "users"),
        Index(None, "org_id", "status", "due_date"),
        Index(None, "org_id", "giver_id"),
        Index(None, "org_id", "receiver_id"),
    )


class HandoffEvent(Base):
    """Append-only: a trigger in the migration rejects UPDATE and DELETE."""

    __tablename__ = "handoff_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    handoff_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actor_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("action IN ('submit', 'accept', 'return')", name="action"),
        CheckConstraint(
            "action <> 'return' OR length(btrim(coalesce(reason, ''))) > 0",
            name="return_has_reason",
        ),
        _org_fk(["handoff_id"], "handoffs"),
        _org_fk(["actor_id"], "users"),
        Index(None, "org_id", "handoff_id"),
    )


class Blocker(Base):
    __tablename__ = "blockers"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    raised_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    resolver_department_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        _org_fk(["task_id"], "tasks"),
        _org_fk(["raised_by"], "users"),
        _org_fk(["resolver_department_id"], "departments"),
        Index(None, "org_id", "task_id"),
    )


class Intervention(Base):
    """Phase 2 (claude.md B5): an action an authorised person took on a blocker
    or handoff. Append-only (trigger in migration 0003). Rows are written only by
    services/interventions.py. actor_role and actor_department_id are a snapshot
    taken when the action was recorded and are never recalculated."""

    __tablename__ = "interventions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    initiative_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    handoff_id: Mapped[int | None] = mapped_column(BigInteger)
    blocker_id: Mapped[int | None] = mapped_column(BigInteger)
    actor_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_department_id: Mapped[int | None] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    previous_criteria: Mapped[str | None] = mapped_column(Text)
    previous_due_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("num_nonnulls(handoff_id, blocker_id) = 1", name="one_target"),
        CheckConstraint("actor_role IN ('hr', 'owner', 'manager')", name="actor_role"),
        CheckConstraint("action IN ('note', 'escalate', 'edit_handoff')", name="action"),
        CheckConstraint("action <> 'escalate' OR blocker_id IS NOT NULL", name="escalate_target"),
        CheckConstraint("action <> 'edit_handoff' OR handoff_id IS NOT NULL", name="edit_target"),
        CheckConstraint(
            "CASE WHEN action = 'edit_handoff'"
            " THEN previous_criteria IS NOT NULL AND previous_due_date IS NOT NULL"
            " ELSE previous_criteria IS NULL AND previous_due_date IS NULL END",
            name="previous_values",
        ),
        CheckConstraint(
            "action = 'edit_handoff' OR length(btrim(coalesce(note, ''))) > 0", name="note_required"
        ),
        _org_fk(["initiative_id"], "initiatives"),
        _org_fk(["handoff_id"], "handoffs"),
        _org_fk(["blocker_id"], "blockers"),
        _org_fk(["actor_id"], "users"),
        _org_fk(["actor_department_id"], "departments"),
        Index(None, "org_id", "initiative_id"),
        Index(None, "org_id", "blocker_id"),
        Index(None, "org_id", "handoff_id"),
    )


class Reflection(Base):
    __tablename__ = "reflections"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    participation_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    learned: Mapped[str] = mapped_column(Text, nullable=False)
    wants_to_develop: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        _org_fk(["participation_id"], "participations"),
    )


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    participation_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    reviewer_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        _org_fk(["participation_id"], "participations"),
        _org_fk(["reviewer_id"], "users"),
    )


class Skill(Base):
    __tablename__ = "skills"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "name"),
    )


class SkillEvidence(Base):
    __tablename__ = "skill_evidence"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    participation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    skill_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("source IN ('self_reported', 'manager_confirmed')", name="source"),
        CheckConstraint(
            "source <> 'manager_confirmed' OR confirmed_by IS NOT NULL", name="confirmed_has_user"
        ),
        _org_fk(["participation_id"], "participations"),
        _org_fk(["skill_id"], "skills"),
        _org_fk(["task_id"], "tasks"),
        _org_fk(["confirmed_by"], "users"),
        Index(None, "org_id", "participation_id"),
    )


# ---------------------------------------------------------------- Phase 1: templates
# Template rows are immutable: a trigger (migration 0002) rejects UPDATE and
# DELETE on all four tables. A change is a new version; initiatives keep the
# version they were created from.


class InitiativeTemplate(Base):
    __tablename__ = "initiative_templates"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "name"),
        CheckConstraint("length(btrim(name)) > 0", name="name_not_empty"),
    )


class TemplateVersion(Base):
    __tablename__ = "template_versions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    template_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "template_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        _org_fk(["template_id"], "initiative_templates"),
    )


class TemplateTask(Base):
    """A template step. department_role is a role name (for example
    "Integration") that creation maps to one of the organization's departments."""

    __tablename__ = "template_tasks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    department_role: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    due_offset_days: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "version_id", "position"),
        # Target of template_dependencies' same-version foreign keys.
        UniqueConstraint("org_id", "version_id", "id"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("due_offset_days >= 0", name="offset_not_negative"),
        CheckConstraint("length(btrim(department_role)) > 0", name="role_not_empty"),
        CheckConstraint("length(btrim(title)) > 0", name="title_not_empty"),
        _org_fk(["version_id"], "template_versions"),
    )


class TemplateDependency(Base):
    """A template link with its handoff criteria. Both steps belong to the same
    version (composite foreign keys on (org_id, version_id, step id))."""

    __tablename__ = "template_dependencies"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    predecessor_template_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    successor_template_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    criteria: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint(
            "org_id", "predecessor_template_task_id", "successor_template_task_id",
            name="uq_template_dependencies_pair",
        ),
        CheckConstraint("predecessor_template_task_id <> successor_template_task_id", name="not_self"),
        CheckConstraint("length(btrim(criteria)) > 0", name="criteria_not_empty"),
        _org_fk(["version_id"], "template_versions"),
        ForeignKeyConstraint(
            ["org_id", "version_id", "predecessor_template_task_id"],
            ["template_tasks.org_id", "template_tasks.version_id", "template_tasks.id"],
            name="fk_template_dependencies_predecessor",
        ),
        ForeignKeyConstraint(
            ["org_id", "version_id", "successor_template_task_id"],
            ["template_tasks.org_id", "template_tasks.version_id", "template_tasks.id"],
            name="fk_template_dependencies_successor",
        ),
        Index(None, "org_id", "version_id"),
    )


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[int] = _org_id()
    actor_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_body: Mapped[Any | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()
    __table_args__ = (
        UniqueConstraint("org_id", "actor_id", "key"),
        _org_fk(["actor_id"], "users"),
    )
