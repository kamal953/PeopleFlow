import type { BlockerMetrics, HandoffMetrics, TaskMetrics } from "../api/client";
import { Empty, ui } from "./ui";

type Props = {
  tasks: TaskMetrics;
  handoffs: HandoffMetrics;
  blockers: BlockerMetrics;
  initiativeTitle?: (id: number) => string;
};

function List({ title, empty, items }: { title: string; empty: string; items: { key: string; main: string; sub: string }[] }) {
  return (
    <div className={`${ui.card} p-4`}>
      <h3 className="mb-2 flex items-center justify-between text-sm font-semibold text-slate-900">
        {title}
        <span className={`rounded-full px-2 py-0.5 text-xs ${items.length ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-600"}`}>
          {items.length}
        </span>
      </h3>
      {items.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <ul className="divide-y divide-slate-100">
          {items.map((i) => (
            <li key={i.key} className="py-2 text-sm">
              <p className="font-medium text-slate-800">{i.main}</p>
              <p className="text-xs text-slate-500">{i.sub}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Delayed tasks, pending and stalled handoffs, and open blockers. */
export default function OperationalLists({ tasks, handoffs, blockers, initiativeTitle }: Props) {
  const where = (id: number) => (initiativeTitle ? `${initiativeTitle(id)} · ` : "");
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <List
        title="Delayed tasks"
        empty="No delayed tasks."
        items={tasks.delayed.map((t) => ({
          key: `t${t.id}`,
          main: t.title,
          sub: `${where(t.initiative_id)}${t.department.name} · ${t.assignee?.name ?? "unassigned"} · due ${t.due_date}`,
        }))}
      />
      <List
        title="Pending handoffs (unaccepted, past due)"
        empty="No pending handoffs."
        items={handoffs.pending.map((h) => ({
          key: `p${h.id}`,
          main: `${h.giver_task.title} → ${h.receiver_task.title}`,
          sub: `${where(h.initiative.id)}${h.status} · ${h.giver.name} → ${h.receiver.name} · due ${h.due_date}`,
        }))}
      />
      <List
        title="Stalled handoffs"
        empty="No stalled handoffs."
        items={handoffs.stalled.map((s, i) => ({
          key: `s${s.handoff.id}-${i}`,
          main: `${s.handoff.giver_task.title} → ${s.handoff.receiver_task.title}`,
          sub: `${where(s.handoff.initiative.id)}${s.reason}`,
        }))}
      />
      <List
        title="Open blockers"
        empty="No open blockers."
        items={blockers.open.map((b) => ({
          key: `b${b.id}`,
          main: `${b.task.title}: ${b.description}`,
          sub: `${where(b.initiative.id)}resolver ${b.resolver_department.name} · raised by ${b.raised_by.name} · ${new Date(b.created_at).toLocaleDateString()}`,
        }))}
      />
    </div>
  );
}
