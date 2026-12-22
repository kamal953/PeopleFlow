import { type FormEvent, useEffect, useState } from "react";
import { api, type Directory, type InitiativeDetail, type Participation, type User } from "../api/client";
import { useAction } from "../api/useAction";
import { demoEmail } from "../demo";
import { PersonOptions } from "./people";
import StatusBadge from "./StatusBadge";
import { Empty, ErrorText, Field, Section, ui } from "./ui";

type Changed = () => Promise<void>;

/** A nomination waiting for the nominee: accept, or decline with a reason. */
export function NominationCard({ nomination, onChanged }: { nomination: Participation; onChanged: Changed }) {
  const { run, busy, error, setError } = useAction();
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");

  async function accept() {
    const done = await run(
      `participation|${nomination.id}|accept`,
      (key) => api.participationAction(nomination.id, "accept", undefined, key),
      "Nomination accepted",
    );
    if (done) await onChanged();
  }

  async function decline() {
    const trimmed = reason.trim();
    if (!trimmed) {
      setError("Enter a reason for declining.");
      return;
    }
    const done = await run(
      `participation|${nomination.id}|decline|${trimmed}`,
      (key) => api.participationAction(nomination.id, "decline", trimmed, key),
      "Nomination declined",
    );
    if (done) await onChanged();
  }

  return (
    <article className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm">
      <p className="font-medium text-slate-900">{nomination.initiative.title}</p>
      <p className="text-slate-700">
        Role: {nomination.role_title} · {nomination.hours_per_week} h/week
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button disabled={busy} onClick={() => void accept()} className={ui.primary}>Accept</button>
        {!declining ? (
          <button disabled={busy} onClick={() => setDeclining(true)} className={ui.secondary}>Decline…</button>
        ) : (
          <>
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason for declining (required)"
              aria-label="Reason for declining"
              maxLength={2000}
              className={`${ui.input} min-w-48 flex-1`}
            />
            <button disabled={busy} onClick={() => void decline()} className={ui.secondary}>Decline</button>
            <button onClick={() => setDeclining(false)} className={ui.secondary}>Cancel</button>
          </>
        )}
      </div>
      <div className="mt-2"><ErrorText message={error} /></div>
    </article>
  );
}

type RowProps = { participation: Participation; canComplete: boolean; canReopen: boolean; onChanged: Changed };

function ParticipantRow({ participation: p, canComplete, canReopen, onChanged }: RowProps) {
  const { run, busy, error } = useAction();

  async function act(action: "complete" | "reopen") {
    const done = await run(
      `participation|${p.id}|${action}`,
      (key) => api.participationAction(p.id, action, undefined, key),
      action === "complete" ? "Participation marked completed" : "Nomination reopened",
    );
    if (done) await onChanged();
  }

  return (
    <li className="px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-slate-900">
            {p.user.name} <span className="font-normal text-slate-500">· {p.department?.name ?? "No department"}</span>
          </p>
          <p className="text-slate-500">
            {p.role_title} · {p.hours_per_week} h/week
          </p>
          {p.status === "declined" && p.decline_reason && (
            <p className="mt-1 text-xs text-slate-600">Declined: “{p.decline_reason}”</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={p.status} />
          {canComplete && p.status === "accepted" && (
            <button disabled={busy} onClick={() => void act("complete")} className={ui.secondary}>
              Mark completed
            </button>
          )}
          {canReopen && p.status === "declined" && (
            <button disabled={busy} onClick={() => void act("reopen")} className={ui.secondary}>
              Reopen
            </button>
          )}
        </div>
      </div>
      <div className="mt-1"><ErrorText message={error} /></div>
    </li>
  );
}

type SectionProps = { initiative: InitiativeDetail; me: User; onChanged: Changed };

/** Participants list; the owner completes participations, HR and the owner reopen declines and nominate. */
export function ParticipantsSection({ initiative, me, onChanged }: SectionProps) {
  const isOwner = initiative.owner.id === me.id;
  const active = initiative.status === "active";
  const canNominate = active && (isOwner || me.role === "hr");

  return (
    <Section title="Participants" count={initiative.participants.length}>
      {initiative.participants.length === 0 ? (
        <Empty>No participants yet.{canNominate ? " Nominate someone below." : ""}</Empty>
      ) : (
        <ul className={`${ui.card} divide-y divide-slate-100`}>
          {initiative.participants.map((p) => (
            <ParticipantRow
              key={p.id}
              participation={p}
              canComplete={isOwner}
              canReopen={canNominate}
              onChanged={onChanged}
            />
          ))}
        </ul>
      )}
      {canNominate && <NominateForm initiative={initiative} onChanged={onChanged} />}
    </Section>
  );
}

function NominateForm({ initiative, onChanged }: { initiative: InitiativeDetail; onChanged: Changed }) {
  const { run, busy, error, setError } = useAction();
  const [directory, setDirectory] = useState<Directory | null>(null);
  const [userId, setUserId] = useState<number | "">("");
  const [roleTitle, setRoleTitle] = useState("");
  const [hours, setHours] = useState("2");

  useEffect(() => {
    api.getDirectory().then(setDirectory, (err: unknown) =>
      setError(err instanceof Error ? err.message : "Could not load people"),
    );
  }, [setError]);

  const taken = new Set(initiative.participants.map((p) => p.user.id));
  const candidates = (directory?.users ?? []).filter((u) => !taken.has(u.id));
  const selected = candidates.find((u) => u.id === userId);
  const selectedEmail = selected ? demoEmail(selected.name) : undefined;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (userId === "") return;
    const body = { user_id: userId, role_title: roleTitle.trim(), hours_per_week: Number(hours) };
    const done = await run(
      `nominate|${initiative.id}|${JSON.stringify(body)}`,
      (key) => api.nominate(initiative.id, body, key),
      "Nomination sent",
    );
    if (done) {
      setUserId("");
      setRoleTitle("");
      await onChanged();
    }
  }

  return (
    <form onSubmit={submit} className={`${ui.card} space-y-3 p-4`}>
      <h3 className="font-medium text-slate-900">Nominate someone</h3>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field
          label="Person"
          className="sm:col-span-2"
          hint={selected && selectedEmail ? `Demo: ${selected.name} answers by signing in as ${selectedEmail}` : undefined}
        >
          <select required value={userId} onChange={(e) => setUserId(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Choose…</option>
            <PersonOptions users={candidates} departments={directory?.departments ?? []} />
          </select>
        </Field>
        <Field label="Role title">
          <input required value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} maxLength={200} className={`${ui.input} w-full`} />
        </Field>
        <Field label="Hours per week">
          <input required type="number" min="0.25" max="168" step="0.25" value={hours} onChange={(e) => setHours(e.target.value)} className={`${ui.input} w-full`} />
        </Field>
      </div>
      <ErrorText message={error} />
      <button disabled={busy} className={ui.primary}>{busy ? "Nominating…" : "Nominate"}</button>
    </form>
  );
}

/** Owner completes the initiative with an outcome note. */
export function CompleteInitiativeForm({ initiative, onChanged }: { initiative: InitiativeDetail; onChanged: Changed }) {
  const { run, busy, error, setError } = useAction();
  const [note, setNote] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = note.trim();
    if (!trimmed) {
      setError("Enter an outcome note.");
      return;
    }
    const done = await run(
      `complete-initiative|${initiative.id}|${trimmed}`,
      (key) => api.completeInitiative(initiative.id, trimmed, key),
      "Initiative completed",
    );
    if (done) await onChanged();
  }

  return (
    <form onSubmit={submit} className={`${ui.card} space-y-3 p-4`}>
      <h3 className="font-medium text-slate-900">Complete this initiative</h3>
      <Field label="Outcome note" hint="Afterwards the initiative is read-only, except marking participations completed.">
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={5000}
          rows={3}
          className={`${ui.input} w-full`}
        />
      </Field>
      <ErrorText message={error} />
      <button disabled={busy} className={ui.primary}>{busy ? "Completing…" : "Complete initiative"}</button>
    </form>
  );
}
