import { useCallback, useEffect, useState } from "react";
import { api, type InitiativeReport } from "../api/client";
import { DevelopmentSummary } from "../components/Development";
import HealthBadge from "../components/HealthBadge";
import OperationalLists from "../components/OperationalLists";
import SampleDataBadge from "../components/SampleDataBadge";
import StatusBadge from "../components/StatusBadge";
import { Empty, LoadError, Loading, Metric, PageHeader, percent, ratioDetail, Section, ui } from "../components/ui";

export default function ReportPage({ initiativeId }: { initiativeId: number }) {
  const [report, setReport] = useState<InitiativeReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setReport(await api.getReport(initiativeId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the report");
    }
  }, [initiativeId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!report) return error ? <LoadError message={error} onRetry={() => void load()} /> : <Loading />;
  const i = report.initiative;
  const t = report.tasks;

  return (
    <div className="space-y-8">
      <header className="space-y-3">
        <PageHeader
          title={i.title}
          badge={<><StatusBadge status={i.status} /><SampleDataBadge /></>}
          subtitle={
            <>
              Initiative report · owner {i.owner.name}
              {i.sponsor && ` · sponsor ${i.sponsor.name}`} · due {i.due_date}
            </>
          }
          actions={<button onClick={() => void load()} className={ui.secondary}>Refresh</button>}
        />
        <div className={`${ui.card} grid gap-3 p-4 text-sm text-slate-700 md:grid-cols-2`}>
          <p><span className="font-medium text-slate-900">Objective:</span> {i.objective}</p>
          <p><span className="font-medium text-slate-900">Success measure:</span> {i.success_measure}</p>
          <p className="md:col-span-2">
            <span className="font-medium text-slate-900">Outcome:</span>{" "}
            {i.outcome_note ?? <span className="text-slate-500">Not completed yet.</span>}
          </p>
          <div className="md:col-span-2"><HealthBadge health={report.health} /></div>
        </div>
      </header>

      <Section title="Operational outcomes">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Metric label="Tasks completed" value={`${t.completed}/${t.total}`} />
          <Metric label="On-time completion" value={percent(t.on_time_completion)} detail={ratioDetail(t.on_time_completion, "on time")} />
          <Metric label="Handoffs accepted" value={`${report.handoffs.accepted}/${report.handoffs.total}`} detail={`${report.handoffs.return_events} return events`} />
          <Metric
            label="Blocker resolution"
            value={report.blockers.average_resolution_hours === null ? "n/a" : `${report.blockers.average_resolution_hours} h`}
            detail={`${report.blockers.resolved} resolved · ${report.blockers.open.length} open`}
          />
        </div>
        <OperationalLists tasks={report.tasks} handoffs={report.handoffs} blockers={report.blockers} />
      </Section>

      <Section title="Employee development">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
          <Metric label="Participants" value={report.participation.participating} detail={`${report.participation.completed} completed`} />
          <Metric label="Feedback completion" value={percent(report.participation.feedback_completion)} detail={ratioDetail(report.participation.feedback_completion, "reviewed")} />
          <Metric
            label="Skills documented"
            value={report.skills_documented.count}
            detail={report.skills_documented.skills.map((s) => s.name).join(", ") || "Manager-confirmed skills"}
          />
        </div>
        {report.development.length === 0 ? (
          <Empty>No participants yet.</Empty>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {report.development.map((r) => (
              <DevelopmentSummary key={r.participation.id} record={r} />
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
