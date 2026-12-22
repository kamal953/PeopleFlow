import { type FormEvent, useState } from "react";
import { api, type DevelopmentRecord, type SkillClaim, type SkillEvidence, type SkillRef } from "../api/client";
import { useAction } from "../api/useAction";
import { ErrorText, ui } from "./ui";

type Changed = () => Promise<void>;

export function SkillList({ skills }: { skills: SkillEvidence[] }) {
  if (skills.length === 0) return <p className="text-sm text-slate-500">No skill evidence yet.</p>;
  return (
    <ul className="flex flex-wrap gap-2">
      {skills.map((s) => (
        <li
          key={s.id}
          className={`rounded-full border px-2.5 py-0.5 text-xs ${
            s.source === "manager_confirmed"
              ? "border-green-200 bg-green-50 text-green-800"
              : "border-slate-200 bg-slate-50 text-slate-700"
          }`}
          title={`Task: ${s.task.title}`}
        >
          {s.skill.name} · {s.source === "manager_confirmed" ? `confirmed by ${s.confirmed_by?.name}` : "self-reported"}
        </li>
      ))}
    </ul>
  );
}

/** Pick (skill, completed task) pairs as evidence. */
function SkillPicker({ record, catalog, claims, onChange }: {
  record: DevelopmentRecord;
  catalog: SkillRef[];
  claims: SkillClaim[];
  onChange: (claims: SkillClaim[]) => void;
}) {
  const [skill, setSkill] = useState<number | "">("");
  const [task, setTask] = useState<number | "">(record.completed_tasks.length === 1 ? record.completed_tasks[0].id : "");
  const name = (id: number) => catalog.find((s) => s.id === id)?.name ?? `#${id}`;
  const taskTitle = (id: number) => record.completed_tasks.find((t) => t.id === id)?.title ?? `#${id}`;

  if (record.completed_tasks.length === 0) {
    return <p className="text-xs text-slate-500">No completed tasks to attach skill evidence to.</p>;
  }
  function add() {
    if (skill === "" || task === "") return;
    if (!claims.some((c) => c.skill_id === skill && c.task_id === task)) onChange([...claims, { skill_id: skill, task_id: task }]);
    setSkill("");
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <select value={skill} onChange={(e) => setSkill(e.target.value === "" ? "" : Number(e.target.value))} className={ui.input} aria-label="Skill">
          <option value="">Skill…</option>
          {catalog.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select value={task} onChange={(e) => setTask(e.target.value === "" ? "" : Number(e.target.value))} className={ui.input} aria-label="Completed task">
          <option value="">Completed task…</option>
          {record.completed_tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>
        <button type="button" onClick={add} disabled={skill === "" || task === ""} className={ui.secondary}>Add skill</button>
      </div>
      {claims.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {claims.map((c) => (
            <li key={`${c.skill_id}-${c.task_id}`} className="flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700">
              {name(c.skill_id)} · {taskTitle(c.task_id)}
              <button type="button" onClick={() => onChange(claims.filter((x) => x !== c))} className="text-slate-500 hover:text-slate-900" aria-label="Remove">×</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Header({ record, showPerson }: { record: DevelopmentRecord; showPerson: boolean }) {
  const p = record.participation;
  return (
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div>
        <p className="font-medium text-slate-900">{showPerson ? p.user.name : p.initiative.title}</p>
        <p className="text-sm text-slate-500">
          {showPerson ? `${p.initiative.title} · ` : ""}{p.role_title}
        </p>
      </div>
      <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${record.review_status === "reviewed" ? "bg-green-100 text-green-800" : "bg-slate-100 text-slate-600"}`}>
        {record.review_status === "reviewed" ? "Reviewed" : "Not reviewed"}
      </span>
    </div>
  );
}

function TextBlock({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <p className={ui.label}>{label}</p>
      <p className="whitespace-pre-line text-sm text-slate-800">{text}</p>
    </div>
  );
}

function ReflectionView({ record }: { record: DevelopmentRecord }) {
  if (!record.reflection_submitted) return <p className="text-sm text-slate-500">No reflection submitted yet.</p>;
  if (!record.reflection) return <p className="text-sm text-slate-500">Reflection submitted.</p>;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <TextBlock label="Learned" text={record.reflection.learned} />
      <TextBlock label="Wants to develop" text={record.reflection.wants_to_develop} />
    </div>
  );
}

function ReviewView({ record }: { record: DevelopmentRecord }) {
  if (!record.review) return null;
  return <TextBlock label={`Review by ${record.review.reviewer.name}`} text={record.review.comment} />;
}

/** The employee's own completed participation: reflection, review, skills. */
export function MyDevelopmentCard({ record, catalog, onChanged }: { record: DevelopmentRecord; catalog: SkillRef[]; onChanged: Changed }) {
  const { run, busy, error, setError } = useAction();
  const [learned, setLearned] = useState("");
  const [wants, setWants] = useState("");
  const [claims, setClaims] = useState<SkillClaim[]>([]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = { learned: learned.trim(), wants_to_develop: wants.trim(), skills: claims };
    if (!body.learned || !body.wants_to_develop) {
      setError("Fill in both reflection fields.");
      return;
    }
    const pid = record.participation.id;
    const done = await run(
      `reflection|${pid}|${JSON.stringify(body)}`,
      (key) => api.submitReflection(pid, body, key),
      "Reflection submitted",
    );
    if (done) await onChanged();
  }

  return (
    <article className={`${ui.card} space-y-4 p-4`}>
      <Header record={record} showPerson={false} />
      {record.reflection_submitted ? (
        <ReflectionView record={record} />
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm font-medium text-slate-800">Your reflection</p>
          <textarea value={learned} onChange={(e) => setLearned(e.target.value)} placeholder="What did you learn?" aria-label="What did you learn?" maxLength={5000} rows={2} className={`${ui.input} w-full`} />
          <textarea value={wants} onChange={(e) => setWants(e.target.value)} placeholder="What do you want to develop next?" aria-label="What do you want to develop next?" maxLength={5000} rows={2} className={`${ui.input} w-full`} />
          <SkillPicker record={record} catalog={catalog} claims={claims} onChange={setClaims} />
          <button disabled={busy} className={ui.primary}>{busy ? "Submitting…" : "Submit reflection"}</button>
        </form>
      )}
      <ReviewView record={record} />
      <div className="space-y-1">
        <p className={ui.label}>Skills</p>
        <SkillList skills={record.skills} />
      </div>
      <ErrorText message={error} />
    </article>
  );
}

/** A direct report's completed participation; the manager writes the review. */
export function TeamDevelopmentCard({ record, catalog, onChanged }: { record: DevelopmentRecord; catalog: SkillRef[]; onChanged: Changed }) {
  const { run, busy, error, setError } = useAction();
  const [comment, setComment] = useState("");
  const [confirm, setConfirm] = useState<number[]>([]);
  const [claims, setClaims] = useState<SkillClaim[]>([]);
  const selfReported = record.skills.filter((s) => s.source === "self_reported");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = { comment: comment.trim(), confirm_evidence_ids: [...confirm].sort((a, b) => a - b), skills: claims };
    if (!body.comment) {
      setError("Write a review comment.");
      return;
    }
    const pid = record.participation.id;
    const done = await run(
      `review|${pid}|${JSON.stringify(body)}`,
      (key) => api.submitReview(pid, body, key),
      "Review submitted",
    );
    if (done) await onChanged();
  }

  return (
    <article className={`${ui.card} space-y-4 p-4`}>
      <Header record={record} showPerson />
      <ReflectionView record={record} />
      {record.review_status === "reviewed" ? (
        <ReviewView record={record} />
      ) : (
        <form onSubmit={submit} className="space-y-3 border-t border-slate-100 pt-3">
          <p className="text-sm font-medium text-slate-800">Your review</p>
          <textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Describe the contribution (no scores or ratings)" aria-label="Review comment" maxLength={5000} rows={3} className={`${ui.input} w-full`} />
          {selfReported.length > 0 && (
            <fieldset className="space-y-1">
              <legend className={ui.label}>Confirm self-reported skills</legend>
              {selfReported.map((s) => (
                <label key={s.id} className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={confirm.includes(s.id)}
                    onChange={() => setConfirm((c) => (c.includes(s.id) ? c.filter((x) => x !== s.id) : [...c, s.id]))}
                  />
                  {s.skill.name} <span className="text-slate-500">· {s.task.title}</span>
                </label>
              ))}
            </fieldset>
          )}
          <SkillPicker record={record} catalog={catalog} claims={claims} onChange={setClaims} />
          <button disabled={busy} className={ui.primary}>{busy ? "Submitting…" : "Submit review"}</button>
        </form>
      )}
      <div className="space-y-1">
        <p className={ui.label}>Skills</p>
        <SkillList skills={record.skills} />
      </div>
      <ErrorText message={error} />
    </article>
  );
}

/** Read-only record for the report: text only when the viewer may read it. */
export function DevelopmentSummary({ record }: { record: DevelopmentRecord }) {
  const p = record.participation;
  return (
    <article className={`${ui.card} space-y-3 p-4`}>
      <Header record={record} showPerson />
      <p className="text-xs text-slate-500">
        Participation {p.status} · reflection {record.reflection_submitted ? "submitted" : "not submitted"}
        {!record.text_visible && (record.reflection_submitted || record.review_status === "reviewed") && " · text visible only to the employee, their manager and HR"}
      </p>
      {record.text_visible && record.reflection && <ReflectionView record={record} />}
      <ReviewView record={record} />
      <SkillList skills={record.skills} />
    </article>
  );
}
