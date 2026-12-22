import type { InitiativeDetail, PlannedLink } from "../api/client";
import { Empty, Section, ui } from "./ui";

const STATUS: Record<PlannedLink["status"], { label: string; className: string }> = {
  created: { label: "Created", className: "bg-green-100 text-green-800" },
  ready: { label: "Ready to create", className: "bg-blue-100 text-blue-800" },
  needs_assignees: { label: "Needs assignees", className: "bg-amber-100 text-amber-800" },
  not_possible: { label: "Not possible", className: "bg-slate-200 text-slate-700" },
};

const REASON: Record<NonNullable<PlannedLink["reason"]>, string> = {
  initiative_completed: "The initiative is completed.",
  predecessor_completed: "The first task is already completed, so this link can no longer be created.",
  successor_started: "The receiving task has already started, so this link can no longer be created.",
  would_cycle: "A link already runs the other way between these tasks, so this one would create a loop.",
};

type Props = {
  initiative: InitiativeDetail;
  /** The owner of an active initiative may create ready links. */
  canCreate: boolean;
  onCreate: (link: PlannedLink) => void;
};

/** The template's links between this initiative's tasks, with what each still needs. */
export default function PlannedLinks({ initiative, canCreate, onCreate }: Props) {
  const task = (id: number) => initiative.tasks.find((t) => t.id === id);
  const links = initiative.planned_links;

  return (
    <Section title="Planned links" count={links.length}>
      <p className="text-sm text-slate-600">
        From the template.{" "}
        {canCreate
          ? "Create each link once both tasks have assignees; its criteria and due date are filled in, and you can change them."
          : "The initiative owner creates each link."}
      </p>
      {links.length === 0 ? (
        <Empty>This template version has no links.</Empty>
      ) : (
        <ul className={`${ui.card} divide-y divide-slate-100 text-sm`}>
          {links.map((link) => {
            const pred = task(link.predecessor_task_id);
            const succ = task(link.successor_task_id);
            const status = STATUS[link.status];
            return (
              <li
                key={`${link.predecessor_task_id}-${link.successor_task_id}`}
                className="flex flex-wrap items-start justify-between gap-3 px-4 py-3"
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="text-slate-800">
                    {pred?.title ?? `#${link.predecessor_task_id}`}{" "}
                    {pred && <span className="text-slate-500">({pred.department.name})</span>}{" "}
                    <span className="text-slate-400">→</span> {succ?.title ?? `#${link.successor_task_id}`}{" "}
                    {succ && <span className="text-slate-500">({succ.department.name})</span>}
                  </p>
                  <p className="text-xs text-slate-600">Criteria: {link.criteria}</p>
                  <p className="text-xs text-slate-500">Suggested due date {link.due_date}, the first task's due date</p>
                  {link.status === "needs_assignees" && (
                    <p className="text-xs text-slate-500">Both tasks need an assignee before the link can be created.</p>
                  )}
                  {link.reason && <p className="text-xs text-slate-500">{REASON[link.reason]}</p>}
                </div>
                <div className="flex items-center gap-2">
                  <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}>
                    {status.label}
                  </span>
                  {canCreate && link.status === "ready" && (
                    <button type="button" onClick={() => onCreate(link)} className={ui.secondary}>
                      Create link
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}
