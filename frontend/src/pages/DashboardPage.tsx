import { useCallback, useEffect, useState } from "react";
import { api, type HrDashboard } from "../api/client";
import HealthBadge from "../components/HealthBadge";
import OperationalLists from "../components/OperationalLists";
import SampleDataBadge from "../components/SampleDataBadge";
import StatusBadge from "../components/StatusBadge";
import { Empty, LoadError, Loading, Metric, PageHeader, percent, ratioDetail, Section, ui } from "../components/ui";

type Props = { onOpenReport: (initiativeId: number) => void; onOpenInitiative: (initiativeId: number) => void };

export default function DashboardPage({ onOpenReport, onOpenInitiative }: Props) {
  const [data, setData] = useState<HrDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.getDashboard());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the dashboard");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const title = (id: number) => data?.initiatives.find((i) => i.id === id)?.title ?? `Initiative #${id}`;

  return (
    <div className="space-y-8">
      <PageHeader
        title="HR dashboard"
        badge={<SampleDataBadge />}
        subtitle="Every figure is calculated from the current records."
        actions={<button onClick={() => void load()} className={ui.secondary}>Refresh</button>}
      />
      {error && <LoadError message={error} onRetry={() => void load()} />}
      {!data && !error && <Loading />}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Metric label="Initiative completion" value={percent(data.initiative_completion)} detail={ratioDetail(data.initiative_completion, "initiatives completed")} />
            <Metric label="On-time task completion" value={percent(data.tasks.on_time_completion)} detail={ratioDetail(data.tasks.on_time_completion, "completed tasks on time")} />
            <Metric label="Pending handoffs" value={data.handoffs.pending.length} detail="Unaccepted and past due" />
            <Metric
              label="Blocker resolution"
              value={data.blockers.average_resolution_hours === null ? "n/a" : `${data.blockers.average_resolution_hours} h`}
              detail={`Average over ${data.blockers.resolved} resolved · ${data.blockers.open.length} open`}
            />
            <Metric label="Returned handoffs" value={data.handoffs.return_events} detail={`Return events · ${data.handoffs.unaccepted_with_return} unaccepted with a return`} />
            <Metric label="Participation" value={data.participation.participating} detail={`Accepted or completed · ${data.participation.completed} completed`} />
            <Metric label="Feedback completion" value={percent(data.participation.feedback_completion)} detail={ratioDetail(data.participation.feedback_completion, "completed participations reviewed")} />
            <Metric
              label="Skills documented"
              value={data.skills_documented.count}
              detail={data.skills_documented.count ? data.skills_documented.skills.map((s) => s.name).join(", ") : "Manager-confirmed skills"}
            />
          </div>

          <Section title="Initiatives">
            {data.initiatives.length === 0 ? (
              <Empty>No initiatives yet.</Empty>
            ) : (
              <>
              {/* Small screens: one card per initiative. */}
              <ul className="space-y-3 md:hidden">
                {data.initiatives.map((i) => (
                  <li key={i.id} className={`${ui.card} space-y-3 p-4 text-sm`}>
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-medium text-slate-900">{i.title}</p>
                      <StatusBadge status={i.status} />
                    </div>
                    <p className="text-slate-500">
                      Owner {i.owner.name} · due {i.due_date} · {i.tasks_completed}/{i.tasks_total} tasks done
                    </p>
                    <HealthBadge health={i.health} />
                    <div className="flex gap-2">
                      <button onClick={() => onOpenInitiative(i.id)} className={ui.secondary}>Open</button>
                      <button onClick={() => onOpenReport(i.id)} className={ui.secondary}>Report</button>
                    </div>
                  </li>
                ))}
              </ul>
              <div className={`${ui.card} hidden overflow-x-auto md:block`}>
                <table className="min-w-full text-sm">
                  <thead className="bg-slate-50 text-left">
                    <tr className={ui.label}>
                      <th className="px-4 py-2">Initiative</th>
                      <th className="px-4 py-2">Owner</th>
                      <th className="px-4 py-2">Due</th>
                      <th className="px-4 py-2">Tasks</th>
                      <th className="px-4 py-2">Status</th>
                      <th className="px-4 py-2">Health</th>
                      <th className="px-4 py-2" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.initiatives.map((i) => (
                      <tr key={i.id} className="align-top">
                        <td className="px-4 py-3 font-medium text-slate-900">{i.title}</td>
                        <td className="px-4 py-3 text-slate-600">{i.owner.name}</td>
                        <td className="whitespace-nowrap px-4 py-3 text-slate-600">{i.due_date}</td>
                        <td className="px-4 py-3 text-slate-600">{i.tasks_completed}/{i.tasks_total}</td>
                        <td className="px-4 py-3"><StatusBadge status={i.status} /></td>
                        <td className="px-4 py-3"><HealthBadge health={i.health} compact /></td>
                        <td className="whitespace-nowrap px-4 py-3 text-right">
                          <button onClick={() => onOpenInitiative(i.id)} className={`${ui.secondary} mr-2`}>Open</button>
                          <button onClick={() => onOpenReport(i.id)} className={ui.secondary}>Report</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              </>
            )}
          </Section>

          <Section title="Needs attention">
            <OperationalLists tasks={data.tasks} handoffs={data.handoffs} blockers={data.blockers} initiativeTitle={title} />
          </Section>
        </>
      )}
    </div>
  );
}
