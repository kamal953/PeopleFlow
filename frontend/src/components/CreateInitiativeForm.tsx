import { type FormEvent, useEffect, useState } from "react";
import {
  api,
  type Directory,
  type InitiativeDetail,
  type NewInitiative,
  type Template,
  type TemplateVersion,
} from "../api/client";
import { useAction } from "../api/useAction";
import { PersonOptions } from "./people";
import { ErrorText, Field, ui } from "./ui";

type Props = {
  onCreated: (initiative: InitiativeDetail) => Promise<void>;
  onCancel: () => void;
};

type RoleRow = { department: number | ""; confirmed: boolean };

/** Today's local date as YYYY-MM-DD. */
function todayIso(): string {
  const now = new Date();
  return new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())).toISOString().slice(0, 10);
}

function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

/**
 * HR only: create an initiative with its owner, sponsor and departments, or
 * from a template. With a template, every role is mapped to a department of
 * this organization: a department is prefilled only when its name matches the
 * role exactly, and HR confirms every row. The template's steps become the
 * first tasks (no assignees); its links are offered as planned links.
 */
export default function CreateInitiativeForm({ onCreated, onCancel }: Props) {
  const { run, busy, error, setError } = useAction();
  const [directory, setDirectory] = useState<Directory | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [title, setTitle] = useState("");
  const [objective, setObjective] = useState("");
  const [successMeasure, setSuccessMeasure] = useState("");
  const [owner, setOwner] = useState<number | "">("");
  const [sponsor, setSponsor] = useState<number | "">("");
  const [dueDate, setDueDate] = useState("");
  const [departments, setDepartments] = useState<number[]>([]);
  const [versionId, setVersionId] = useState<number | "">("");
  const [roles, setRoles] = useState<Record<string, RoleRow>>({});
  const [startDate, setStartDate] = useState("");

  useEffect(() => {
    api.getDirectory().then(setDirectory, (err: unknown) =>
      setError(err instanceof Error ? err.message : "Could not load people and departments"),
    );
    api.listTemplates().then(setTemplates, (err: unknown) =>
      setError(err instanceof Error ? err.message : "Could not load templates"),
    );
  }, [setError]);

  const versions: { template: Template; version: TemplateVersion }[] = templates.flatMap((t) =>
    t.versions.map((v) => ({ template: t, version: v })),
  );
  const chosen = versions.find((x) => x.version.id === versionId);

  function chooseVersion(id: number | "") {
    setVersionId(id);
    const picked = versions.find((x) => x.version.id === id)?.version;
    const rows: Record<string, RoleRow> = {};
    for (const role of picked?.roles ?? []) {
      // Prefill only on an exact name match; never guess. HR still confirms it.
      const match = directory?.departments.find((d) => d.name === role);
      rows[role] = { department: match ? match.id : "", confirmed: false };
    }
    setRoles(rows);
  }

  function setRole(role: string, row: RoleRow) {
    setRoles((current) => ({ ...current, [role]: row }));
  }

  function toggleDepartment(id: number) {
    setDepartments((current) => (current.includes(id) ? current.filter((d) => d !== id) : [...current, id]));
  }

  const lastOffset = chosen ? Math.max(0, ...chosen.version.steps.map((s) => s.due_offset_days)) : 0;
  const earliestDue = chosen ? addDays(startDate || todayIso(), lastOffset) : null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (owner === "") return;
    const base = {
      title: title.trim(),
      objective: objective.trim(),
      success_measure: successMeasure.trim(),
      owner_id: owner,
      ...(sponsor === "" ? {} : { sponsor_id: sponsor }),
      due_date: dueDate,
    };
    let body: NewInitiative;
    if (chosen) {
      const roleNames = chosen.version.roles;
      if (roleNames.some((r) => roles[r]?.department === "" || !roles[r]?.confirmed)) {
        setError("Choose and confirm a department for every template role.");
        return;
      }
      const picked = roleNames.map((r) => roles[r].department as number);
      if (new Set(picked).size !== picked.length) {
        setError("Each template role needs a different department.");
        return;
      }
      body = {
        ...base,
        template_version_id: chosen.version.id,
        department_map: Object.fromEntries(roleNames.map((r, i) => [r, picked[i]])),
        ...(startDate ? { start_date: startDate } : {}),
      };
    } else {
      if (departments.length === 0) {
        setError("Choose at least one department.");
        return;
      }
      body = { ...base, department_ids: [...departments].sort((a, b) => a - b) };
    }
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
      {versions.length > 0 && (
        <Field label="Start from a template (optional)">
          <select
            value={versionId}
            onChange={(e) => chooseVersion(e.target.value === "" ? "" : Number(e.target.value))}
            className={`${ui.input} w-full`}
          >
            <option value="">No template</option>
            {versions.map(({ template, version }) => (
              <option key={version.id} value={version.id}>
                {template.name} (version {version.version})
              </option>
            ))}
          </select>
        </Field>
      )}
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
        <Field label="Due date" hint={earliestDue ? `On or after ${earliestDue}, when the last step is due.` : undefined}>
          <input
            required
            type="date"
            value={dueDate}
            min={earliestDue ?? undefined}
            onChange={(e) => setDueDate(e.target.value)}
            className={`${ui.input} w-full`}
          />
        </Field>
      </div>

      {chosen ? (
        <div className="space-y-4 rounded-md bg-slate-50 p-3 sm:p-4">
          <p className="text-sm text-slate-700">{chosen.template.description}</p>
          <fieldset className="space-y-2">
            <legend className="mb-1 text-xs font-medium text-slate-600">Template roles and departments</legend>
            <p className="text-xs text-slate-500">
              Each role needs a different department. A department is filled in only when its name matches the role
              exactly; confirm every row.
            </p>
            {chosen.version.roles.map((role) => {
              const row = roles[role] ?? { department: "", confirmed: false };
              return (
                <div key={role} className="grid items-center gap-2 sm:grid-cols-[12rem_1fr_auto]">
                  <span className="text-sm font-medium text-slate-800">{role}</span>
                  <select
                    aria-label={`Department for ${role}`}
                    value={row.department}
                    onChange={(e) =>
                      setRole(role, {
                        department: e.target.value === "" ? "" : Number(e.target.value),
                        confirmed: e.target.value !== "",  // choosing a department is a confirmation
                      })
                    }
                    className={`${ui.input} w-full`}
                  >
                    <option value="">Choose…</option>
                    {directory?.departments.map((d) => (
                      <option key={d.id} value={d.id}>{d.name}</option>
                    ))}
                  </select>
                  <label className="flex items-center gap-1.5 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={row.confirmed}
                      disabled={row.department === ""}
                      onChange={(e) => setRole(role, { ...row, confirmed: e.target.checked })}
                    />
                    Confirmed
                  </label>
                </div>
              );
            })}
          </fieldset>
          <Field label="Start date (optional)" hint="Leave empty to start today. Task due dates count from this date.">
            <input type="date" value={startDate} min={todayIso()} onChange={(e) => setStartDate(e.target.value)} className={`${ui.input} w-full sm:w-56`} />
          </Field>
          <div>
            <p className="text-xs font-medium text-slate-600">Tasks created from the template (no assignees yet)</p>
            <ol className="mt-1 space-y-0.5 text-sm text-slate-700">
              {chosen.version.steps.map((s) => (
                <li key={s.id}>
                  {s.position}. {s.title} <span className="text-slate-500">· {s.department_role} · due {addDays(startDate || todayIso(), s.due_offset_days)}</span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      ) : (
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
      )}
      <ErrorText message={error} />
      <div className="flex flex-wrap gap-2">
        <button disabled={busy || !directory} className={ui.primary}>{busy ? "Creating…" : "Create initiative"}</button>
        <button type="button" onClick={onCancel} className={ui.secondary}>Cancel</button>
      </div>
    </form>
  );
}
