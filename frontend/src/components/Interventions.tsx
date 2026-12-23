import { useState } from "react";
import {
  api,
  type InitiativeDetail,
  type InitiativeIntervention,
  type InterventionAction,
  type InterventionOutcome,
} from "../api/client";
import { useAction } from "../api/useAction";
import { notify } from "./toast";
import { Empty, ErrorText, Section, ui } from "./ui";

// Phase 2 interventions (claude.md B5). Wording stays factual: an outcome is
// what happened *after* the intervention, never "because of" it, and an
// escalation is "recorded", never "notified" or "delivered".

export const ACTION_LABEL: Record<InterventionAction, string> = {
  note: "Note",
  escalate: "Escalation",
  edit_handoff: "Handoff edit",
};

function days(n: number): string {
  return n === 0 ? "less than a day" : `${n} day${n === 1 ? "" : "s"}`;
}

/** The computed outcome in words. */
export function outcomeText(o: InterventionOutcome): string {
  const after = `${days(o.days)} after the intervention`;
  switch (o.status) {
    case "resolved":
      return `Resolved ${after}`;
    case "open":
      return `Still open, ${after}`;
    case "accepted":
      return `Accepted ${after}`;
    case "unaccepted":
      return `Still unaccepted, ${after}${o.overdue ? " · overdue" : ""}`;
  }
}

export function OutcomeLine({ outcome }: { outcome: InterventionOutcome }) {
  const done = outcome.status === "resolved" || outcome.status === "accepted";
  return (
    <p className={`text-xs font-medium ${done ? "text-green-800" : "text-slate-700"}`}>
      Outcome: {outcomeText(outcome)}
    </p>
  );
}

export function when(iso: string): string {
  return new Date(iso).toLocaleString();
}

type Target = { kind: "blocker"; id: number } | { kind: "handoff"; id: number };

/**
 * The "Intervene" control on a Portfolio item. `canEscalate` only decides what
 * the form offers; the server checks the permission for this record again.
 */
export function InterveneButton({
  initiativeId,
  target,
  canEscalate,
  onDone,
}: {
  initiativeId: number;
  target: Target;
  canEscalate: boolean;
  onDone: () => Promise<void>;
}) {
  const { run, busy, error, setError } = useAction();
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState<"note" | "escalate">("note");
  const [note, setNote] = useState("");

  async function submit() {
    const trimmed = note.trim();
    if (!trimmed) {
      setError(action === "escalate" ? "Enter a note for the escalation." : "Enter a note.");
      return;
    }
    const body = {
      action,
      note: trimmed,
      ...(target.kind === "blocker" ? { blocker_id: target.id } : { handoff_id: target.id }),
    };
    const created = await run(
      `intervention|${initiativeId}|${target.kind}|${target.id}|${action}|${trimmed}`,
      (key) => api.createIntervention(initiativeId, body, key),
    );
    if (!created) return;
    if (action === "escalate") {
      notify(
        created.recipients === "none"
          ? "Escalation recorded. There is no other manager of the resolver department."
          : "Escalation recorded",
      );
    } else {
      notify("Note recorded");
    }
    setNote("");
    setAction("note");
    setOpen(false);
    await onDone();
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className={ui.secondary}>
        Intervene
      </button>
    );
  }

  const kind = target.kind === "blocker" ? "blocker" : "handoff";
  return (
    <div className="w-full space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3">
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="sr-only">Action</legend>
        <label className="flex items-center gap-1.5">
          <input type="radio" name={`action-${kind}-${target.id}`} checked={action === "note"} onChange={() => setAction("note")} />
          Add a note
        </label>
        {canEscalate && (
          <label className="flex items-center gap-1.5">
            <input
              type="radio"
              name={`action-${kind}-${target.id}`}
              checked={action === "escalate"}
              onChange={() => setAction("escalate")}
            />
            Escalate to the resolver department
          </label>
        )}
      </fieldset>
      {action === "escalate" && (
        <p className="text-xs text-slate-600">
          Records an escalation for every other manager of the resolver department. Sample data: nothing is sent; one
          escalation per person per blocker.
        </p>
      )}
      <textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={2}
        maxLength={5000}
        aria-label={action === "escalate" ? "Escalation note" : "Note"}
        placeholder={`What you did or asked for on this ${kind} (required)`}
        className={`${ui.input} w-full`}
      />
      <ErrorText message={error} />
      <div className="flex gap-2">
        <button disabled={busy} onClick={() => void submit()} className={ui.primary}>
          {busy ? "Recording…" : action === "escalate" ? "Record escalation" : "Record note"}
        </button>
        <button
          disabled={busy}
          onClick={() => {
            setOpen(false);
            setError(null);
          }}
          className={ui.secondary}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

/** Interventions section of the initiative page, after Blockers. */
export function InitiativeInterventions({ initiative }: { initiative: InitiativeDetail }) {
  const taskTitle = (id: number) => initiative.tasks.find((t) => t.id === id)?.title ?? `Task #${id}`;

  function target(i: InitiativeIntervention): string {
    if (i.blocker_id !== null) {
      const b = initiative.blockers.find((x) => x.id === i.blocker_id);
      return b ? `Blocker on ${b.task.title}` : "Blocker";
    }
    const h = initiative.handoffs.find((x) => x.id === i.handoff_id);
    return h ? `Handoff ${taskTitle(h.giver_task.id)} → ${taskTitle(h.receiver_task.id)}` : "Handoff";
  }

  return (
    <Section title="Interventions" count={initiative.interventions.length}>
      <p className="text-sm text-slate-600">
        Recorded actions on blockers and handoffs. Each outcome is calculated from the records and says what happened
        after the intervention, not what caused it.
      </p>
      {initiative.interventions.length === 0 ? (
        <Empty>No interventions recorded.</Empty>
      ) : (
        <ul className={`${ui.card} divide-y divide-slate-100`}>
          {initiative.interventions.map((i) => (
            <li key={i.id} className="space-y-1 p-4 text-sm">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-medium text-slate-900">
                  {ACTION_LABEL[i.action]} <span className="font-normal text-slate-500">· {target(i)}</span>
                </p>
                <span className="text-xs text-slate-500">{when(i.created_at)}</span>
              </div>
              {i.detail === "full" && (
                <>
                  <p className="text-xs text-slate-500">
                    By {i.actor.name} ({i.actor_label})
                  </p>
                  {i.note && <p className="text-slate-700">{i.note}</p>}
                  {i.previous_criteria !== null && (
                    <p className="text-xs text-slate-500">
                      Previously: due {i.previous_due_date}; criteria “{i.previous_criteria}”
                    </p>
                  )}
                </>
              )}
              <OutcomeLine outcome={i.outcome} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
