import { type FormEvent, useEffect, useState } from "react";
import { api, type Directory, type InitiativeDetail } from "../api/client";
import { useAction } from "../api/useAction";
import { PersonOptions } from "./people";
import { ErrorText, Field, ui } from "./ui";

type Props = {
  onCreated: (initiative: InitiativeDetail) => Promise<void>;
  onCancel: () => void;
};

/** HR only: create an initiative with its owner, sponsor and departments. */
export default function CreateInitiativeForm({ onCreated, onCancel }: Props) {
  const { run, busy, error, setError } = useAction();
  const [directory, setDirectory] = useState<Directory | null>(null);
  const [title, setTitle] = useState("");
  const [objective, setObjective] = useState("");
  const [successMeasure, setSuccessMeasure] = useState("");
  const [owner, setOwner] = useState<number | "">("");
  const [sponsor, setSponsor] = useState<number | "">("");
  const [dueDate, setDueDate] = useState("");
  const [departments, setDepartments] = useState<number[]>([]);

  useEffect(() => {
    api.getDirectory().then(setDirectory, (err: unknown) =>
      setError(err instanceof Error ? err.message : "Could not load people and departments"),
    );
  }, [setError]);

  function toggleDepartment(id: number) {
    setDepartments((current) => (current.includes(id) ? current.filter((d) => d !== id) : [...current, id]));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (owner === "") return;
    if (departments.length === 0) {
      setError("Choose at least one department.");
      return;
    }
    const body = {
      title: title.trim(),
      objective: objective.trim(),
      success_measure: successMeasure.trim(),
      owner_id: owner,
      ...(sponsor === "" ? {} : { sponsor_id: sponsor }),
      due_date: dueDate,
      department_ids: [...departments].sort((a, b) => a - b),
    };
    const created = await run(
      `create-initiative|${JSON.stringify(body)}`,
      (key) => api.createInitiative(body, key),
      "Initiative created",
    );
    if (created) await onCreated(created);
  }

  const people = directory?.users ?? [];

  return (
    <form onSubmit={submit} className={`${ui.card} space-y-4 p-4 sm:p-5`}>
      <h3 className="text-base font-semibold text-slate-900">New initiative</h3>
      <Field label="Title">
        <input required value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} className={`${ui.input} w-full`} />
      </Field>
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Objective">
          <textarea required value={objective} onChange={(e) => setObjective(e.target.value)} maxLength={5000} rows={3} className={`${ui.input} w-full`} />
        </Field>
        <Field label="Success measure">
          <textarea required value={successMeasure} onChange={(e) => setSuccessMeasure(e.target.value)} maxLength={5000} rows={3} className={`${ui.input} w-full`} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Owner">
          <select required value={owner} onChange={(e) => setOwner(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Choose…</option>
            <PersonOptions users={people} departments={directory?.departments ?? []} />
          </select>
        </Field>
        <Field label="Sponsor (optional)">
          <select value={sponsor} onChange={(e) => setSponsor(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">No sponsor</option>
            <PersonOptions users={people} departments={directory?.departments ?? []} />
          </select>
        </Field>
        <Field label="Due date">
          <input required type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className={`${ui.input} w-full`} />
        </Field>
      </div>
      <fieldset>
        <legend className="mb-1 text-xs font-medium text-slate-600">Departments involved</legend>
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-700">
          {directory?.departments.map((d) => (
            <label key={d.id} className="flex items-center gap-1.5">
              <input type="checkbox" checked={departments.includes(d.id)} onChange={() => toggleDepartment(d.id)} />
              {d.name}
            </label>
          ))}
        </div>
      </fieldset>
      <ErrorText message={error} />
      <div className="flex flex-wrap gap-2">
        <button disabled={busy || !directory} className={ui.primary}>{busy ? "Creating…" : "Create initiative"}</button>
        <button type="button" onClick={onCancel} className={ui.secondary}>Cancel</button>
      </div>
    </form>
  );
}
