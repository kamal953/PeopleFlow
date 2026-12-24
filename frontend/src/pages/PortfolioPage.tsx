import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  api,
  type CommittedHours,
  type HrIntervention,
  type HrPortfolio,
  type InitiativeRef,
  type InterventionAction,
  type ManagerIntervention,
  type ManagerPortfolio,
  type Portfolio,
  type ReturnPairCounts,
  type TemplateStepRef,
  type TemplateStepsFinding,
} from "../api/client";
import { ACTION_LABEL, InterveneButton, OutcomeLine, when } from "../components/Interventions";
import SampleDataBadge from "../components/SampleDataBadge";
import StatusBadge from "../components/StatusBadge";
import { Chip, Empty, LoadError, Loading, PageHeader, Section, ui } from "../components/ui";

// Findings across active initiatives, computed by the server on every request.
// The wording stays factual (counts, days, statuses), never a verdict such as
// "overloaded". Lists keep the server's alphabetical order and are never ranked.

type Props = { onOpenInitiative: (initiativeId: number) => void };
type Linker = (initiative: InitiativeRef) => ReactNode;
type Reload = () => Promise<void>;

const COMMITTED_HOURS_NOTE =
  "Sum of the hours a week recorded on each person's accepted participations in active initiatives, sorted by name. It records commitments; it does not measure availability or workload.";

function plural(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

/** "a Training task", "an Integration task": the article follows the first letter. */
function withArticle(word: string | undefined): string {
  const w = word ?? "";
  return `${/^[aeiou]/i.test(w) ? "an" : "a"} ${w}`;
}

function blockerAge(days: number): string {
  return days === 0 ? "Blocker opened today" : `Blocker open ${plural(days, "day")}`;
}

function hours(n: number): string {
  return `${Number(n.toFixed(2))} h`;
}

function Note({ children }: { children: ReactNode }) {
  return <p className="text-sm text-slate-600">{children}</p>;
}

function Count({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="font-semibold text-slate-900">{value}</dd>
    </div>
  );
}

function ReturnPairCard({ pair, children }: { pair: ReturnPairCounts; children?: ReactNode }) {
  return (
    <article className={`${ui.card} space-y-3 p-4`}>
      <h3 className="text-sm font-semibold text-slate-900">
        {pair.giver_department.name} → {pair.receiver_department.name}
      </h3>
      <dl className="grid grid-cols-3 gap-2 text-sm">
        <Count label="Return events" value={pair.return_events} />
        <Count label="Handoffs returned" value={pair.handoffs_returned} />
        <Count label="Still unaccepted" value={pair.handoffs_unaccepted} />
      </dl>
      {children}
    </article>
  );
}

function CommittedHoursSection({ rows, note, empty, link }: { rows: CommittedHours[]; note: string; empty: string; link: Linker }) {
  return (
    <Section title="Committed hours" count={rows.length}>
      <Note>{note}</Note>
      {rows.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <div className={`${ui.card} overflow-x-auto`}>
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left">
              <tr className={ui.label}>
                <th className="px-4 py-2">Person</th>
                <th className="px-4 py-2">Department</th>
                <th className="whitespace-nowrap px-4 py-2">Hours a week</th>
                <th className="px-4 py-2">Initiatives</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.person.id} className="align-top">
                  <td className="px-4 py-3 font-medium text-slate-900">{r.person.name}</td>
                  <td className="px-4 py-3 text-slate-600">{r.department?.name ?? "No department"}</td>
                  <td className="px-4 py-3 text-slate-900">{hours(r.hours_per_week)}</td>
                  <td className="px-4 py-3">
                    <ul className="space-y-0.5">
                      {r.initiatives.map((c) => (
                        <li key={c.initiative.id} className="flex flex-wrap items-baseline gap-x-2">
                          {link(c.initiative)}
                          <span className="text-xs text-slate-500">{hours(c.hours_per_week)} a week</span>
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function StepCell({ steps }: { steps: TemplateStepRef[] }) {
  return (
    <>
      <span className="font-medium text-slate-900">{steps.map((s) => `Step ${s.position}`).join(" → ")}</span>
      <span className="block text-xs text-slate-500">{steps.map((s) => s.title).join(" → ")}</span>
    </>
  );
}

function TemplateFinding({ finding, link }: { finding: TemplateStepsFinding; link: Linker }) {
  const th = "px-3 py-2";
  const td = "px-3 py-2 text-slate-700";
  return (
    <article className={`${ui.card} space-y-4 p-4`}>
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-slate-900">
          {finding.template} · version {finding.version}
        </h3>
        <p className="text-xs text-slate-500">Used by {plural(finding.initiatives.length, "active initiative")}:</p>
        <ul className="flex flex-wrap gap-x-4 gap-y-0.5">
          {finding.initiatives.map((i) => (
            <li key={i.id}>{link(i)}</li>
          ))}
        </ul>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <caption className="pb-1 text-left text-xs font-medium text-slate-600">Links</caption>
          <thead className="bg-slate-50 text-left">
            <tr className={ui.label}>
              <th className={th}>Link</th>
              <th className={th}>Created in</th>
              <th className={th}>Returned at least once</th>
              <th className={th}>Return events</th>
              <th className={th}>Overdue now</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {finding.links.map((l) => (
              <tr key={`${l.from_step.position}-${l.to_step.position}`} className="align-top">
                <td className={td}><StepCell steps={[l.from_step, l.to_step]} /></td>
                <td className={td}>{plural(l.initiatives_created, "initiative")}</td>
                <td className={td}>{plural(l.handoffs_returned, "handoff")}</td>
                <td className={td}>{l.return_events}</td>
                <td className={td}>{plural(l.overdue_now, "handoff")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <caption className="pb-1 text-left text-xs font-medium text-slate-600">Steps</caption>
          <thead className="bg-slate-50 text-left">
            <tr className={ui.label}>
              <th className={th}>Step</th>
              <th className={th}>Role</th>
              <th className={th}>Overdue now</th>
              <th className={th}>Completed after due date</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {finding.steps.map((s) => (
              <tr key={s.step.position} className="align-top">
                <td className={td}><StepCell steps={[s.step]} /></td>
                <td className={td}>{s.step.department_role}</td>
                <td className={td}>{plural(s.tasks_overdue_now, "task")}</td>
                <td className={td}>{plural(s.tasks_completed_late, "task")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}

function TargetText({ children }: { children: ReactNode }) {
  return <p className="text-slate-800">{children}</p>;
}

function InterventionMeta({ action, createdAt, by }: { action: InterventionAction; createdAt: string; by: string }) {
  return (
    <p className="text-xs text-slate-500">
      {ACTION_LABEL[action]} · {when(createdAt)} · by {by}
    </p>
  );
}

const INTERVENTIONS_NOTE =
  "Recorded actions on open blockers and unaccepted handoffs in active initiatives. Each outcome is calculated from the records and says what happened after the intervention, not what caused it.";

function HrInterventions({ rows, link }: { rows: HrIntervention[]; link: Linker }) {
  return (
    <Section title="Interventions" count={rows.length}>
      <Note>{INTERVENTIONS_NOTE}</Note>
      {rows.length === 0 ? (
        <Empty>No interventions recorded in active initiatives.</Empty>
      ) : (
        <ul className={`${ui.card} divide-y divide-slate-100`}>
          {rows.map((i) => (
            <li key={i.id} className="space-y-1 p-4 text-sm">
              <div>{link(i.initiative)}</div>
              <TargetText>
                {i.target.kind === "blocker" ? (
                  <>
                    Blocker on <span className="text-slate-500">{i.target.task_department?.name}:</span>{" "}
                    {i.target.task?.title} · resolver {i.target.resolver_department?.name}
                  </>
                ) : (
                  <>
                    Handoff <span className="text-slate-500">{i.target.giver_department?.name}:</span>{" "}
                    {i.target.giver_task?.title} → <span className="text-slate-500">{i.target.receiver_department?.name}:</span>{" "}
                    {i.target.receiver_task?.title}
                  </>
                )}
              </TargetText>
              <InterventionMeta action={i.action} createdAt={i.created_at} by={`${i.actor.name} (${i.actor_label})`} />
              {i.note && <p className="text-slate-700">{i.note}</p>}
              {i.previous_criteria !== null && (
                <p className="text-xs text-slate-500">
                  Previously: due {i.previous_due_date}; criteria “{i.previous_criteria}”
                </p>
              )}
              <OutcomeLine outcome={i.outcome} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function ManagerInterventions({ rows, link }: { rows: ManagerIntervention[]; link: Linker }) {
  return (
    <Section title="Interventions" count={rows.length}>
      <Note>
        Your own interventions in full, and others on items that involve your department, shown with the author's role
        only. {INTERVENTIONS_NOTE}
      </Note>
      {rows.length === 0 ? (
        <Empty>No interventions recorded on items that involve your department.</Empty>
      ) : (
        <ul className={`${ui.card} divide-y divide-slate-100`}>
          {rows.map((i) => (
            <li key={i.id} className="space-y-1 p-4 text-sm">
              <div>{link(i.initiative)}</div>
              <TargetText>
                {i.target.kind === "blocker" ? (
                  <>
                    Blocker on {i.target.your_task ? i.target.your_task.title : `${withArticle(i.target.task_department?.name)} task`} ·
                    resolver {i.target.resolver_department?.name}
                  </>
                ) : (
                  <>
                    Handoff {i.target.giver_department?.name} → {i.target.receiver_department?.name}
                    {i.target.your_task && <> · your task: {i.target.your_task.title}</>}
                  </>
                )}
              </TargetText>
              <InterventionMeta
                action={i.action}
                createdAt={i.created_at}
                by={i.detail === "own" ? "you" : i.actor_label}
              />
              {i.detail === "own" && i.note && <p className="text-slate-700">{i.note}</p>}
              {i.detail === "own" && i.previous_criteria !== null && (
                <p className="text-xs text-slate-500">
                  Previously: due {i.previous_due_date}; criteria “{i.previous_criteria}”
                </p>
              )}
              <OutcomeLine outcome={i.outcome} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function HrView({ p, link, reload }: { p: HrPortfolio; link: Linker; reload: Reload }) {
  return (
    <>
      <Section title="Waiting on a department" count={p.waiting_on_departments.length}>
        <Note>
          Open blockers, grouped by the department asked to resolve them. A group is shared when its blockers come from
          two or more initiatives.
        </Note>
        {p.waiting_on_departments.length === 0 ? (
          <Empty>No open blockers in active initiatives.</Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {p.waiting_on_departments.map((d) => (
              <article key={d.department.id} className={`${ui.card} space-y-2 p-4`}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">{d.department.name}</h3>
                  {d.shared && <Chip>Shared</Chip>}
                </div>
                <p className="text-xs text-slate-500">
                  {plural(d.open_blockers, "open blocker")} from {plural(d.initiatives, "initiative")}
                </p>
                <ul className="divide-y divide-slate-100">
                  {d.blockers.map((b) => (
                    <li key={b.blocker_id} className="space-y-1 py-2 text-sm">
                      <div>{link(b.initiative)}</div>
                      <p className="text-slate-800">{b.task.title}</p>
                      <p className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span>{b.task_department.name} task</span>
                        <StatusBadge status={b.task_status} />
                        <span>{blockerAge(b.days_open)}</span>
                      </p>
                      <InterveneButton
                        initiativeId={b.initiative.id}
                        target={{ kind: "blocker", id: b.blocker_id }}
                        canEscalate
                        onDone={reload}
                      />
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        )}
      </Section>

      <Section title="Repeated returns between departments" count={p.repeated_returns.length}>
        <Note>
          Handoffs returned by the receiving department, counted by giving → receiving department. A pair is listed at
          two or more return events.
        </Note>
        {p.repeated_returns.length === 0 ? (
          <Empty>No pair of departments has two or more return events.</Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {p.repeated_returns.map((r) => (
              <ReturnPairCard key={`${r.giver_department.id}-${r.receiver_department.id}`} pair={r}>
                <div className="text-sm">
                  <p className="text-xs text-slate-500">Initiatives</p>
                  <ul className="mt-0.5 space-y-0.5">
                    {r.initiatives.map((i) => (
                      <li key={i.id}>{link(i)}</li>
                    ))}
                  </ul>
                </div>
              </ReturnPairCard>
            ))}
          </div>
        )}
      </Section>

      <Section title="Overdue handoffs" count={p.overdue_handoffs.length}>
        <Note>Handoffs not yet accepted and past their due date.</Note>
        {p.overdue_handoffs.length === 0 ? (
          <Empty>No overdue handoffs.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {p.overdue_handoffs.map((h) => (
              <li key={h.handoff_id} className="space-y-1 p-4 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  {link(h.initiative)}
                  <span className="text-xs text-slate-500">{plural(h.days_overdue, "day")} overdue</span>
                </div>
                <p className="text-slate-800">
                  <span className="text-slate-500">{h.giver_department.name}:</span> {h.giver_task.title}
                  {" → "}
                  <span className="text-slate-500">{h.receiver_department.name}:</span> {h.receiver_task.title}
                </p>
                <p className="text-xs text-slate-500">
                  The receiving task is {h.successor_overdue ? "also overdue" : "not overdue"}.
                </p>
                <InterveneButton
                  initiativeId={h.initiative.id}
                  target={{ kind: "handoff", id: h.handoff_id }}
                  canEscalate={false}
                  onDone={reload}
                />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Template steps" count={p.template_steps.length}>
        <Note>Counts per link and step for each template version used by two or more active initiatives.</Note>
        {p.template_steps.length === 0 ? (
          <Empty>No template version is used by two or more active initiatives.</Empty>
        ) : (
          p.template_steps.map((t) => <TemplateFinding key={`${t.template}-${t.version}`} finding={t} link={link} />)
        )}
      </Section>

      <HrInterventions rows={p.interventions} link={link} />

      <CommittedHoursSection
        rows={p.committed_hours}
        note={COMMITTED_HOURS_NOTE}
        empty="No accepted participations in active initiatives."
        link={link}
      />
    </>
  );
}

function ManagerView({ p, link, reload }: { p: ManagerPortfolio; link: Linker; reload: Reload }) {
  const dept = p.department?.name ?? "Your department";
  const summary = p.waiting_on_you_summary;
  return (
    <>
      <Section title="Waiting on your department">
        <Note>
          {summary.open_blockers === 0
            ? `No open blocker in an active initiative names ${dept} as its resolver.`
            : `${dept} is the resolver for ${plural(summary.open_blockers, "open blocker")} from ${plural(summary.initiatives, "initiative")}.`}
          {summary.shared && " Shared: the blockers come from two or more initiatives."}
        </Note>
        {p.waiting_on_you.length > 0 && (
          <>
            <p className="text-xs font-medium text-slate-600">On other departments' tasks (their task titles are not shown)</p>
            <ul className={`${ui.card} divide-y divide-slate-100`}>
              {p.waiting_on_you.map((w) => (
                <li key={w.blocker_id} className="space-y-1 p-4 text-sm">
                  <div>{link(w.initiative)}</div>
                  <p className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span>{w.task_department.name} task</span>
                    <StatusBadge status={w.task_status} />
                    <span>{blockerAge(w.days_open)}</span>
                  </p>
                  <InterveneButton
                    initiativeId={w.initiative.id}
                    target={{ kind: "blocker", id: w.blocker_id }}
                    canEscalate={false}
                    onDone={reload}
                  />
                </li>
              ))}
            </ul>
          </>
        )}
      </Section>

      <Section title="Your department's tasks with an open blocker" count={p.your_tasks_waiting.length}>
        {p.your_tasks_waiting.length === 0 ? (
          <Empty>No open blocker on your department's tasks.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {p.your_tasks_waiting.map((y) => (
              <li key={y.blocker_id} className="space-y-1 p-4 text-sm">
                <div>{link(y.initiative)}</div>
                <p className="text-slate-800">{y.task.title}</p>
                <p className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <StatusBadge status={y.task_status} />
                  <span>Resolver: {y.resolver_department.name}</span>
                  <span>{blockerAge(y.days_open)}</span>
                </p>
                <InterveneButton
                  initiativeId={y.initiative.id}
                  target={{ kind: "blocker", id: y.blocker_id }}
                  canEscalate={y.resolver_department.id !== p.department?.id}
                  onDone={reload}
                />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Repeated returns between departments" count={p.return_pairs.length}>
        <Note>Pairs that include your department, counted by giving → receiving department and listed at two or more return events.</Note>
        {p.return_pairs.length === 0 ? (
          <Empty>No pair that includes your department has two or more return events.</Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {p.return_pairs.map((r) => (
              <ReturnPairCard key={`${r.giver_department.id}-${r.receiver_department.id}`} pair={r} />
            ))}
          </div>
        )}
      </Section>

      <Section title="Overdue handoffs" count={p.overdue_handoffs.length}>
        <Note>
          Handoffs your department gives or receives that are not yet accepted and past their due date. The other side
          shows its department only.
        </Note>
        {p.overdue_handoffs.length === 0 ? (
          <Empty>No overdue handoffs for your department.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {p.overdue_handoffs.map((h) => (
              <li key={h.handoff_id} className="space-y-1 p-4 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  {link(h.initiative)}
                  <span className="text-xs text-slate-500">{plural(h.days_overdue, "day")} overdue</span>
                </div>
                <p className="text-slate-800">
                  {h.side === "giver" ? (
                    <>
                      <span className="text-slate-500">{dept}:</span> {h.your_task.title} → {h.other_department.name}
                    </>
                  ) : (
                    <>
                      {h.other_department.name} → <span className="text-slate-500">{dept}:</span> {h.your_task.title}
                    </>
                  )}
                </p>
                <p className="text-xs text-slate-500">
                  The receiving task ({h.side === "giver" ? h.other_department.name : "yours"}) is{" "}
                  {h.successor_overdue ? "also overdue" : "not overdue"}.
                </p>
                <InterveneButton
                  initiativeId={h.initiative.id}
                  target={{ kind: "handoff", id: h.handoff_id }}
                  canEscalate={false}
                  onDone={reload}
                />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <ManagerInterventions rows={p.interventions} link={link} />

      <CommittedHoursSection
        rows={p.committed_hours}
        note={`Your direct reports only. ${COMMITTED_HOURS_NOTE}`}
        empty="None of your direct reports has an accepted participation in an active initiative."
        link={link}
      />
    </>
  );
}

export default function PortfolioPage({ onOpenInitiative }: Props) {
  const [data, setData] = useState<{ portfolio: Portfolio; readable: Set<number> } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [portfolio, initiatives] = await Promise.all([api.getPortfolio(), api.listInitiatives()]);
      setData({ portfolio, readable: new Set(initiatives.map((i) => i.id)) });
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the portfolio");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Opening a record still goes through V1's permissions: only initiatives that
  // GET /initiatives returns for this user are links; the rest are plain text.
  const link: Linker = (i) =>
    data?.readable.has(i.id) ? (
      <button onClick={() => onOpenInitiative(i.id)} className={ui.link}>
        {i.title}
      </button>
    ) : (
      <span className="text-sm font-medium text-slate-900">{i.title}</span>
    );

  const p = data?.portfolio;
  let subtitle = "Findings across active initiatives, calculated from the current records.";
  if (p?.view === "hr") subtitle = "Findings across all active initiatives, calculated from the current records.";
  if (p?.view === "manager") {
    subtitle = p.department
      ? `Items that involve your department, ${p.department.name}, across active initiatives. Calculated from the current records.`
      : "Your account has no department, so only your direct reports' committed hours can be shown.";
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Portfolio"
        badge={<SampleDataBadge />}
        subtitle={subtitle}
        actions={
          <button onClick={() => void load()} className={ui.secondary}>
            Refresh
          </button>
        }
      />
      {error && <LoadError message={error} onRetry={() => void load()} />}
      {!data && !error && <Loading />}
      {p?.view === "hr" && <HrView p={p} link={link} reload={load} />}
      {p?.view === "manager" && <ManagerView p={p} link={link} reload={load} />}
    </div>
  );
}
