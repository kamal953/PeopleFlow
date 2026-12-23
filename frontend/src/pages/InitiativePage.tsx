import { useCallback, useEffect, useRef, useState } from "react";
import { api, type InitiativeDetail, type PlannedLink, type User } from "../api/client";
import BlockerCard from "../components/BlockerCard";
import HandoffCard from "../components/HandoffCard";
import HealthBadge from "../components/HealthBadge";
import { InitiativeInterventions } from "../components/Interventions";
import { CreateTaskForm, DependencyForm, type LinkPrefill } from "../components/OwnerForms";
import { CompleteInitiativeForm, ParticipantsSection } from "../components/Participations";
import PlannedLinks from "../components/PlannedLinks";
import StatusBadge from "../components/StatusBadge";
import TaskRow from "../components/TaskRow";
import { Chip, Empty, LoadError, Loading, PageHeader, Section, ui } from "../components/ui";

type Props = { initiativeId: number; me: User; onOpenReport: () => void };

export default function InitiativePage({ initiativeId, me, onOpenReport }: Props) {
  const [initiative, setInitiative] = useState<InitiativeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [linkPrefill, setLinkPrefill] = useState<LinkPrefill | null>(null);
  const linkFormRef = useRef<HTMLDivElement>(null);

  function createPlannedLink(link: PlannedLink) {
    setLinkPrefill({
      pred: link.predecessor_task_id,
      succ: link.successor_task_id,
      criteria: link.criteria,
      dueDate: link.due_date,
      nonce: Date.now(),
    });
    linkFormRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      setInitiative(await api.getInitiative(initiativeId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the initiative");
    } finally {
      setRefreshing(false);
    }
  }, [initiativeId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!initiative) {
    return error ? <LoadError message={error} onRetry={() => void load()} /> : <Loading />;
  }

  const isOwner = initiative.owner.id === me.id;
  const active = initiative.status === "active";
  const taskTitle = (id: number) => initiative.tasks.find((t) => t.id === id)?.title ?? `#${id}`;
  const handoffStatus = (id: number | null) => initiative.handoffs.find((h) => h.id === id)?.status;

  return (
    <div className="space-y-8">
      <PageHeader
        title={initiative.title}
        badge={<StatusBadge status={initiative.status} />}
        subtitle={
          <>
            Owner {initiative.owner.name}
            {isOwner && " (you)"}
            {initiative.sponsor && ` · sponsor ${initiative.sponsor.name}`} · due {initiative.due_date}
          </>
        }
        actions={
          <>
            <button onClick={onOpenReport} className={ui.secondary}>Report</button>
            <button onClick={() => void load()} disabled={refreshing} className={ui.secondary}>
              {refreshing ? "Refreshing…" : "Refresh"}
            </button>
          </>
        }
      />
      {error && <LoadError message={error} onRetry={() => void load()} />}

      <div className={`${ui.card} grid gap-4 p-4 sm:p-5 md:grid-cols-3`}>
        <div className="space-y-3 md:col-span-2">
          <div>
            <p className={ui.label}>Objective</p>
            <p className="text-sm text-slate-800">{initiative.objective}</p>
          </div>
          <div>
            <p className={ui.label}>Success measure</p>
            <p className="text-sm text-slate-800">{initiative.success_measure}</p>
          </div>
          <div>
            <p className={ui.label}>Departments</p>
            <div className="mt-1 flex flex-wrap gap-1.5">
              {initiative.departments.map((d) => <Chip key={d.id}>{d.name}</Chip>)}
            </div>
          </div>
          {initiative.template && (
            <div>
              <p className={ui.label}>Template</p>
              <p className="text-sm text-slate-800">
                From template: {initiative.template.name}, version {initiative.template.version}
              </p>
            </div>
          )}
          {initiative.status === "completed" && (
            <div className="rounded-md border border-green-200 bg-green-50 p-3 text-sm text-slate-800">
              <p className="font-medium text-green-900">
                Completed{initiative.completed_at && ` on ${new Date(initiative.completed_at).toLocaleDateString()}`}
              </p>
              <p>{initiative.outcome_note}</p>
            </div>
          )}
        </div>
        <div>
          <p className={ui.label}>Health</p>
          <div className="mt-1"><HealthBadge health={initiative.health} /></div>
        </div>
      </div>

      <ParticipantsSection initiative={initiative} me={me} onChanged={load} />

      <Section title="Tasks" count={initiative.tasks.length}>
        {initiative.tasks.length === 0 ? (
          <Empty>No tasks yet.{isOwner && active ? " Add the first one below." : ""}</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {initiative.tasks.map((t) => (
              <TaskRow
                key={t.id}
                task={t}
                me={me}
                isOwner={isOwner}
                participants={initiative.participants}
                departments={initiative.departments}
                hasOutgoingHandoffs={initiative.dependencies.some((d) => d.predecessor_task_id === t.id && d.handoff_id !== null)}
                onChanged={load}
              />
            ))}
          </ul>
        )}
        {isOwner && active && (
          <div className="grid gap-4 lg:grid-cols-2">
            <CreateTaskForm initiative={initiative} onChanged={load} />
            <div ref={linkFormRef}>
              <DependencyForm key={linkPrefill?.nonce ?? 0} initiative={initiative} onChanged={load} initial={linkPrefill} />
            </div>
          </div>
        )}
      </Section>

      {initiative.template && (
        <PlannedLinks initiative={initiative} canCreate={isOwner && active} onCreate={createPlannedLink} />
      )}

      <Section title="Dependencies" count={initiative.dependencies.length}>
        {initiative.dependencies.length === 0 ? (
          <Empty>No dependencies between tasks.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100 text-sm`}>
            {initiative.dependencies.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
                <span className="text-slate-800">
                  {taskTitle(d.predecessor_task_id)} <span className="text-slate-400">→</span> {taskTitle(d.successor_task_id)}
                </span>
                {d.handoff_id !== null ? (
                  <span className="flex items-center gap-2 text-slate-500">
                    Handoff <StatusBadge status={handoffStatus(d.handoff_id) ?? "draft"} />
                  </span>
                ) : (
                  <span className="text-slate-500">Same department</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Handoffs" count={initiative.handoffs.length}>
        {initiative.handoffs.length === 0 ? (
          <Empty>No handoffs. A handoff is created when two linked tasks belong to different departments.</Empty>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {initiative.handoffs.map((h) => (
              <HandoffCard
                key={h.id}
                handoff={h}
                me={me}
                onChanged={load}
                ownerEdit={isOwner && active ? { initiativeId: initiative.id } : undefined}
              />
            ))}
          </div>
        )}
      </Section>

      <Section title="Blockers" count={initiative.blockers.length}>
        {initiative.blockers.length === 0 ? (
          <Empty>No blockers have been reported.</Empty>
        ) : (
          <div className="space-y-3">
            {initiative.blockers.map((b) => (
              <BlockerCard
                key={b.id}
                blocker={b}
                canResolve={isOwner || (me.role === "manager" && me.department_id === b.resolver_department.id)}
                onChanged={load}
              />
            ))}
          </div>
        )}
      </Section>

      <InitiativeInterventions initiative={initiative} />

      {isOwner && active && (
        <Section title="Finish">
          <CompleteInitiativeForm initiative={initiative} onChanged={load} />
        </Section>
      )}
    </div>
  );
}
