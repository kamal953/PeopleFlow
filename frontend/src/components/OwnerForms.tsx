import { type FormEvent, useState } from "react";
import { api, type InitiativeDetail } from "../api/client";
import { useAction } from "../api/useAction";
import { participantLabel } from "./people";
import { ErrorText, Field, ui } from "./ui";

type Props = { initiative: InitiativeDetail; onChanged: () => Promise<void> };

export function CreateTaskForm({ initiative, onChanged }: Props) {
  const { run, busy, error } = useAction();
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState<number | "">("");
  const [dueDate, setDueDate] = useState("");
  const [assignee, setAssignee] = useState<number | "">("");
  const eligible = initiative.participants.filter((p) => p.status === "accepted");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (department === "") return;
    const body = {
      title: title.trim(),
      department_id: department,
      due_date: dueDate,
      ...(assignee === "" ? {} : { assignee_id: assignee }),
    };
    const done = await run(
      `create-task|${JSON.stringify(body)}`,
      (key) => api.createTask(initiative.id, body, key),
      "Task created",
    );
    if (done) {
      setTitle("");
      setDueDate("");
      setAssignee("");
      await onChanged();
    }
  }

  return (
    <form onSubmit={submit} className={`${ui.card} space-y-3 p-4`}>
      <h3 className="font-medium text-slate-900">New task</h3>
      <Field label="Title">
        <input required value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} className={`${ui.input} w-full`} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Department">
          <select required value={department} onChange={(e) => setDepartment(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Choose…</option>
            {initiative.departments.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Due date">
          <input required type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className={`${ui.input} w-full`} />
        </Field>
        <Field label="Assignee">
          <select value={assignee} onChange={(e) => setAssignee(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Unassigned</option>
            {eligible.map((p) => (
              <option key={p.user.id} value={p.user.id}>{participantLabel(p)}</option>
            ))}
          </select>
        </Field>
      </div>
      <ErrorText message={error} />
      <button disabled={busy} className={ui.primary}>{busy ? "Creating…" : "Create task"}</button>
    </form>
  );
}

/** Values from a planned link; the page remounts the form (key) to apply them. */
export type LinkPrefill = { pred: number; succ: number; criteria: string; dueDate: string; nonce: number };

export function DependencyForm({ initiative, onChanged, initial }: Props & { initial?: LinkPrefill | null }) {
  const { run, busy, error } = useAction();
  const [pred, setPred] = useState<number | "">(initial?.pred ?? "");
  const [succ, setSucc] = useState<number | "">(initial?.succ ?? "");
  const [criteria, setCriteria] = useState(initial?.criteria ?? "");
  const [dueDate, setDueDate] = useState(initial?.dueDate ?? "");
  const fromPlannedLink = !!initial && pred === initial.pred && succ === initial.succ;

  const predTask = initiative.tasks.find((t) => t.id === pred);
  const succTask = initiative.tasks.find((t) => t.id === succ);
  const crossDepartment = !!predTask && !!succTask && predTask.department.id !== succTask.department.id;
  const predecessors = initiative.tasks.filter((t) => t.status !== "completed");
  const successors = initiative.tasks.filter((t) => t.status === "not_started");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pred === "" || succ === "") return;
    const body = {
      predecessor_task_id: pred,
      successor_task_id: succ,
      ...(crossDepartment ? { criteria: criteria.trim(), due_date: dueDate } : {}),
    };
    const done = await run(
      `dependency|${JSON.stringify(body)}`,
      (key) => api.createDependency(body, key),
      crossDepartment ? "Dependency linked and handoff drafted" : "Dependency linked",
    );
    if (done) {
      setPred("");
      setSucc("");
      setCriteria("");
      setDueDate("");
      await onChanged();
    }
  }

  return (
    <form onSubmit={submit} className={`${ui.card} space-y-3 p-4`}>
      <h3 className="font-medium text-slate-900">New dependency</h3>
      {fromPlannedLink && (
        <p className="text-xs text-slate-500">Filled in from a planned link. Change the criteria or due date if needed.</p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Predecessor (finishes first)">
          <select required value={pred} onChange={(e) => setPred(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Choose…</option>
            {predecessors.map((t) => (
              <option key={t.id} value={t.id}>#{t.id} {t.title} ({t.department.name})</option>
            ))}
          </select>
        </Field>
        <Field label="Successor (waits)">
          <select required value={succ} onChange={(e) => setSucc(e.target.value === "" ? "" : Number(e.target.value))} className={`${ui.input} w-full`}>
            <option value="">Choose…</option>
            {successors.map((t) => (
              <option key={t.id} value={t.id}>#{t.id} {t.title} ({t.department.name})</option>
            ))}
          </select>
        </Field>
      </div>
      {crossDepartment && (
        <div className="grid gap-3 rounded-md bg-slate-50 p-3 sm:grid-cols-3">
          <Field label="Handoff acceptance criteria" className="sm:col-span-2">
            <input required value={criteria} onChange={(e) => setCriteria(e.target.value)} maxLength={2000} className={`${ui.input} w-full`} />
          </Field>
          <Field label="Handoff due date">
            <input required type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className={`${ui.input} w-full`} />
          </Field>
          <p className="text-xs text-slate-500 sm:col-span-3">Different departments: a draft handoff will be created.</p>
        </div>
      )}
      <ErrorText message={error} />
      <button disabled={busy} className={ui.primary}>{busy ? "Linking…" : "Link tasks"}</button>
    </form>
  );
}
