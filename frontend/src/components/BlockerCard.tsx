import { useState } from "react";
import { api, type Blocker } from "../api/client";
import { useAction } from "../api/useAction";
import { ErrorText, ui } from "./ui";

type Props = { blocker: Blocker; canResolve: boolean; onChanged: () => Promise<void> };

export default function BlockerCard({ blocker, canResolve, onChanged }: Props) {
  const { run, busy, error, setError } = useAction();
  const [note, setNote] = useState("");
  const open = blocker.resolved_at === null;

  async function resolve() {
    const trimmed = note.trim();
    if (!trimmed) {
      setError("Enter a resolution note.");
      return;
    }
    const done = await run(
      `blocker|${blocker.id}|resolve|${trimmed}`,
      (key) => api.resolveBlocker(blocker.id, trimmed, key),
      "Blocker resolved",
    );
    if (done) {
      setNote("");
      await onChanged();
    }
  }

  return (
    <article className={`rounded-lg border p-4 text-sm ${open ? "border-red-200 bg-red-50" : "border-slate-200 bg-white"}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="font-medium text-slate-900">
          {blocker.task.title} <span className="font-normal text-slate-500">· {blocker.initiative.title}</span>
        </p>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${open ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}
        >
          {open ? "Open" : "Resolved"}
        </span>
      </div>
      <p className="mt-1 text-slate-700">{blocker.description}</p>
      <p className="mt-1 text-xs text-slate-500">
        Raised by {blocker.raised_by.name} · resolver: {blocker.resolver_department.name} ·{" "}
        {new Date(blocker.created_at).toLocaleString()}
      </p>
      {!open && (
        <p className="mt-2 rounded-md bg-green-50 px-2 py-1 text-xs text-green-900">
          Resolved {new Date(blocker.resolved_at!).toLocaleString()}: {blocker.resolution_note}
        </p>
      )}
      {open && canResolve && (
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Resolution note (required)"
            aria-label="Resolution note"
            maxLength={2000}
            className={`${ui.input} min-w-48 flex-1`}
          />
          <button disabled={busy} onClick={() => void resolve()} className={ui.primary}>
            {busy ? "Resolving…" : "Resolve"}
          </button>
        </div>
      )}
      <div className="mt-2"><ErrorText message={error} /></div>
    </article>
  );
}
