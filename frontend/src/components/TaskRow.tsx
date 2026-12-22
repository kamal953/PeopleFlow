import { useState } from "react";
import { api, type DepartmentRef, type Participant, type Task, type TaskAction, type User } from "../api/client";
import { useAction } from "../api/useAction";
import { participantLabel } from "./people";
import StatusBadge from "./StatusBadge";
import { ErrorText, ui } from "./ui";

type Props = {
  task: Task;
  me: User;
  isOwner: boolean;
  participants: Participant[];
  departments: DepartmentRef[];
  hasOutgoingHandoffs: boolean;
  onChanged: () => Promise<void>;
};

export default function TaskRow({ task, me, isOwner, participants, departments, hasOutgoingHandoffs, onChanged }: Props) {
  const { run, busy, error, setError } = useAction();
  const [assignee, setAssignee] = useState<number | "">("");
  const [blockerOpen, setBlockerOpen] = useState(false);
  const [resolverDept, setResolverDept] = useState<number | "">("");
  const [description, setDescription] = useState("");

  const isAssignee = task.assignee?.id === me.id;
  const eligible = participants.filter((p) => p.status === "accepted");

  async function act(action: TaskAction) {
    const done = await run(
      `task|${task.id}|${action}`,
      (key) => api.taskAction(task.id, action, key),
      action === "start" ? "Task started" : "Task completed",
    );
    if (done) await onChanged();
  }

  async function assign() {
    if (assignee === "") return;
    const done = await run(
      `task|${task.id}|assign|${assignee}`,
      (key) => api.assignTask(task.id, assignee, key),
      "Task assigned",
    );
    if (done) {
      setAssignee("");
      await onChanged();
    }
  }

  async function reportBlocker() {
    const text = description.trim();
    if (resolverDept === "" || !text) {
      setError("Choose a resolver department and describe the blocker.");
      return;
    }
    const done = await run(
      `task|${task.id}|blocker|${resolverDept}|${text}`,
      (key) => api.reportBlocker(task.id, resolverDept, text, key),
      "Blocker reported",
    );
    if (done) {
      setDescription("");
      setResolverDept("");
      setBlockerOpen(false);
      await onChanged();
    }
  }

  return (
    <li className="px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-slate-900">{task.title}</p>
          <p className="text-slate-500">
            {task.department.name} · {task.assignee ? task.assignee.name : "unassigned"}
            {isAssignee && " (you)"} · due {task.due_date}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={task.status} />
          {isAssignee && task.status === "not_started" && (
            <button disabled={busy} onClick={() => void act("start")} className={ui.primary}>Start</button>
          )}
          {isAssignee && task.status === "in_progress" && !hasOutgoingHandoffs && (
            <button disabled={busy} onClick={() => void act("complete")} className={ui.success}>Complete</button>
          )}
          {isAssignee && (task.status === "in_progress" || task.status === "blocked") && (
            <button onClick={() => setBlockerOpen((v) => !v)} className={ui.dangerOutline}>
              {blockerOpen ? "Cancel" : "Report blocker"}
            </button>
          )}
        </div>
      </div>

      {isAssignee && task.status === "in_progress" && hasOutgoingHandoffs && (
        <p className="mt-1 text-xs text-slate-500">Completes automatically when its outgoing handoffs are accepted.</p>
      )}

      {isOwner && task.status === "not_started" && (
        <div className="mt-2 flex flex-wrap gap-2">
          <select
            value={assignee}
            onChange={(e) => setAssignee(e.target.value === "" ? "" : Number(e.target.value))}
            aria-label={task.assignee ? "Reassign task to" : "Assign task to"}
            className={ui.input}
          >
            <option value="">{task.assignee ? "Reassign to…" : "Assign to…"}</option>
            {eligible.map((p) => (
              <option key={p.user.id} value={p.user.id}>{participantLabel(p)}</option>
            ))}
          </select>
          <button disabled={busy || assignee === ""} onClick={() => void assign()} className={ui.secondary}>
            Assign
          </button>
        </div>
      )}

      {blockerOpen && (
        <div className="mt-3 flex flex-wrap gap-2 rounded-md border border-red-100 bg-red-50 p-3">
          <select
            value={resolverDept}
            onChange={(e) => setResolverDept(e.target.value === "" ? "" : Number(e.target.value))}
            aria-label="Resolver department"
            className={ui.input}
          >
            <option value="">Resolver department…</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What is blocking you?"
            aria-label="Blocker description"
            maxLength={2000}
            className={`${ui.input} min-w-48 flex-1`}
          />
          <button disabled={busy} onClick={() => void reportBlocker()} className={ui.danger}>
            {busy ? "Reporting…" : "Report"}
          </button>
        </div>
      )}
      <div className="mt-2"><ErrorText message={error} /></div>
    </li>
  );
}
