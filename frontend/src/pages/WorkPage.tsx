import { useCallback, useEffect, useState } from "react";
import { api, type InitiativeSummary, type SkillRef, type User, type Work } from "../api/client";
import BlockerCard from "../components/BlockerCard";
import CreateInitiativeForm from "../components/CreateInitiativeForm";
import { MyDevelopmentCard, TeamDevelopmentCard } from "../components/Development";
import HandoffCard from "../components/HandoffCard";
import { NominationCard } from "../components/Participations";
import StatusBadge from "../components/StatusBadge";
import { Empty, LoadError, Loading, Metric, PageHeader, Section, ui } from "../components/ui";

type Props = { me: User; onOpenInitiative: (id: number) => void };

export default function WorkPage({ me, onOpenInitiative }: Props) {
  const [work, setWork] = useState<Work | null>(null);
  const [initiatives, setInitiatives] = useState<InitiativeSummary[]>([]);
  const [skills, setSkills] = useState<SkillRef[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const [w, i] = await Promise.all([api.myWork(), api.listInitiatives()]);
      setWork(w);
      setInitiatives(i);
      if (w.development.length + w.team_development.length > 0) {
        setSkills((await api.getDirectory()).skills);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your work");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const header = (
    <PageHeader
      title="My work"
      subtitle={`${me.name} · ${me.role === "hr" ? "HR" : me.role === "manager" ? "Manager" : "Employee"}`}
      actions={
        <button onClick={() => void load()} disabled={refreshing} className={ui.secondary}>
          {refreshing ? "Refreshing…" : "Refresh"}
        </button>
      }
    />
  );

  if (!work) {
    return (
      <div className="space-y-6">
        {header}
        {error ? <LoadError message={error} onRetry={() => void load()} /> : <Loading />}
      </div>
    );
  }

  const openTasks = work.tasks.filter((t) => t.status !== "completed").length;
  const handoffsToAct = work.handoffs.filter(
    (h) =>
      (h.giver.id === me.id && (h.status === "draft" || h.status === "returned")) ||
      (h.receiver.id === me.id && h.status === "submitted"),
  ).length;
  const developmentToDo =
    work.development.filter((r) => !r.reflection_submitted).length +
    work.team_development.filter((r) => r.review_status === "not reviewed").length;

  return (
    <div className="space-y-8">
      {header}
      {error && <LoadError message={error} onRetry={() => void load()} />}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric label="Open tasks" value={openTasks} detail={`${work.tasks.length} assigned in total`} />
        <Metric label="Handoffs needing you" value={handoffsToAct} detail="To submit, accept or return" />
        <Metric label="Nominations" value={work.nominations.length} detail="Waiting for your answer" />
        <Metric label="Development to do" value={developmentToDo} detail="Reflections or reviews to write" />
      </div>

      {work.nominations.length > 0 && (
        <Section title="Nominations for you" count={work.nominations.length}>
          <div className="space-y-3">
            {work.nominations.map((n) => (
              <NominationCard key={n.id} nomination={n} onChanged={load} />
            ))}
          </div>
        </Section>
      )}

      {work.blockers_to_resolve.length > 0 && (
        <Section title="Blockers for you to resolve" count={work.blockers_to_resolve.length}>
          <div className="space-y-3">
            {work.blockers_to_resolve.map((b) => (
              <BlockerCard key={b.id} blocker={b} canResolve onChanged={load} />
            ))}
          </div>
        </Section>
      )}

      <Section
        title="Handoffs"
        count={work.handoffs.length}
      >
        {work.handoffs.length === 0 ? (
          <Empty>You are not giving or receiving any handoffs.</Empty>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {work.handoffs.map((h) => (
              <HandoffCard key={h.id} handoff={h} me={me} onChanged={load} />
            ))}
          </div>
        )}
      </Section>

      <Section title="My tasks" count={work.tasks.length}>
        {work.tasks.length === 0 ? (
          <Empty>No tasks are assigned to you.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {work.tasks.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">{t.title}</p>
                  <p className="text-slate-500">
                    {t.initiative.title} · due {t.due_date}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={t.status} />
                  <button onClick={() => onOpenInitiative(t.initiative.id)} className={ui.secondary}>
                    Open
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {work.team_development.length > 0 && (
        <Section title="Team development" count={work.team_development.length}>
          <div className="grid gap-4 lg:grid-cols-2">
            {work.team_development.map((r) => (
              <TeamDevelopmentCard key={r.participation.id} record={r} catalog={skills} onChanged={load} />
            ))}
          </div>
        </Section>
      )}

      {work.development.length > 0 && (
        <Section title="My development" count={work.development.length}>
          <div className="grid gap-4 lg:grid-cols-2">
            {work.development.map((r) => (
              <MyDevelopmentCard key={r.participation.id} record={r} catalog={skills} onChanged={load} />
            ))}
          </div>
        </Section>
      )}

      <Section
        title="Initiatives"
        count={initiatives.length}
        actions={
          me.role === "hr" && !creating ? (
            <button onClick={() => setCreating(true)} className={ui.primary}>New initiative</button>
          ) : undefined
        }
      >
        {creating && (
          <CreateInitiativeForm
            onCancel={() => setCreating(false)}
            onCreated={async (created) => {
              setCreating(false);
              await load();
              onOpenInitiative(created.id);
            }}
          />
        )}
        {initiatives.length === 0 ? (
          <Empty>No initiatives are visible to you yet.</Empty>
        ) : (
          <ul className={`${ui.card} divide-y divide-slate-100`}>
            {initiatives.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <div className="min-w-0">
                  <button onClick={() => onOpenInitiative(i.id)} className={ui.link}>{i.title}</button>
                  <p className="text-slate-500">
                    Owner {i.owner.name} · due {i.due_date}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={i.status} />
                  <button onClick={() => onOpenInitiative(i.id)} className={ui.secondary}>Open</button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
