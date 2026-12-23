import { useState } from "react";
import { api, type Handoff, type HandoffAction, type User } from "../api/client";
import { useAction } from "../api/useAction";
import { EditHandoffForm } from "./Interventions";
import StatusBadge from "./StatusBadge";
import { ErrorText, ui } from "./ui";

const EVENT: Record<HandoffAction, { label: string; dot: string }> = {
  submit: { label: "Submitted", dot: "bg-blue-500" },
  accept: { label: "Accepted", dot: "bg-green-600" },
  return: { label: "Returned", dot: "bg-orange-500" },
};

const SUCCESS: Record<HandoffAction, string> = {
  submit: "Handoff submitted",
  accept: "Handoff accepted",
  return: "Handoff returned to the giver",
};

type Props = {
  handoff: Handoff;
  me: User;
  onChanged: () => Promise<void>;
  /** Initiative page only: the owner of an active initiative may edit draft and returned handoffs. */
  ownerEdit?: { initiativeId: number };
};

export default function HandoffCard({ handoff, me, onChanged, ownerEdit }: Props) {
  const { run, busy, error, setError } = useAction();
  const [reason, setReason] = useState("");

  const isGiver = me.id === handoff.giver.id;
  const isReceiver = me.id === handoff.receiver.id;
  const canSubmit = isGiver && (handoff.status === "draft" || handoff.status === "returned");
  const canRespond = isReceiver && handoff.status === "submitted";
  const needsAction = canSubmit || canRespond;

  async function act(action: HandoffAction) {
    const trimmed = reason.trim();
    if (action === "return" && !trimmed) {
      setError("Enter a reason before returning the handoff.");
      return;
    }
    const body = action === "return" ? trimmed : undefined;
    const done = await run(
      `handoff|${handoff.id}|${action}|${body ?? ""}`,
      (key) => api.handoffEvent(handoff.id, action, body, key),
      SUCCESS[action],
    );
    if (done) {
      setReason("");
      await onChanged();
    }
  }

  return (
    <article className={`${ui.card} p-4 ${needsAction ? "border-blue-300 ring-1 ring-blue-100" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-slate-500">{handoff.initiative.title}</p>
          <h3 className="font-medium text-slate-900">
            {handoff.giver_task.title} <span className="text-slate-400">→</span> {handoff.receiver_task.title}
          </h3>
          <p className="text-sm text-slate-600">
            {handoff.giver.name}
            {isGiver && " (you)"} <span className="text-slate-400">→</span> {handoff.receiver.name}
            {isReceiver && " (you)"} · due {handoff.due_date}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={handoff.status} />
          {needsAction && <span className="text-xs font-medium text-blue-700">Your turn</span>}
        </div>
      </div>

      <div className="mt-3 rounded-md bg-slate-50 p-3 text-sm text-slate-700">
        <p className={ui.label}>Acceptance criteria</p>
        <p>{handoff.criteria}</p>
      </div>
      <p className="mt-2 flex items-center gap-2 text-xs text-slate-500">
        Giver task <StatusBadge status={handoff.giver_task.status} />
      </p>

      {handoff.events.length > 0 && (
        <ol className="mt-4 space-y-3 border-l border-slate-200 pl-4 text-sm">
          {handoff.events.map((e) => (
            <li key={e.id} className="relative">
              <span
                aria-hidden
                className={`absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-white ${EVENT[e.action].dot}`}
              />
              <p className="text-slate-800">
                <span className="font-medium">{EVENT[e.action].label}</span> by {e.actor.name}
              </p>
              <p className="text-xs text-slate-500">{new Date(e.created_at).toLocaleString()}</p>
              {e.reason && (
                <p className="mt-1 rounded-md border-l-2 border-orange-300 bg-orange-50 px-2 py-1 text-slate-800">
                  {e.reason}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}

      {needsAction && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          {canSubmit && (
            <button disabled={busy} onClick={() => void act("submit")} className={ui.primary}>
              {busy ? "Submitting…" : handoff.status === "returned" ? "Resubmit" : "Submit"}
            </button>
          )}
          {canRespond && (
            <>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required to return)"
                aria-label="Reason for returning"
                maxLength={2000}
                rows={2}
                className={`${ui.input} w-full`}
              />
              <div className="flex flex-wrap gap-2">
                <button disabled={busy} onClick={() => void act("accept")} className={ui.success}>Accept</button>
                <button disabled={busy} onClick={() => void act("return")} className={ui.warnOutline}>Return</button>
              </div>
            </>
          )}
        </div>
      )}
      <div className="mt-2"><ErrorText message={error} /></div>
      {ownerEdit && (handoff.status === "draft" || handoff.status === "returned") && (
        <EditHandoffForm initiativeId={ownerEdit.initiativeId} handoff={handoff} onDone={onChanged} />
      )}
    </article>
  );
}
