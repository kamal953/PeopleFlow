import type { Health } from "../api/client";

const STYLE: Record<Health["status"], string> = {
  on_track: "bg-green-100 text-green-800",
  at_risk: "bg-amber-100 text-amber-800",
  stalled: "bg-red-100 text-red-800",
};

const LABEL: Record<Health["status"], string> = {
  on_track: "On track",
  at_risk: "At risk",
  stalled: "Stalled",
};

export default function HealthBadge({ health, compact = false }: { health: Health; compact?: boolean }) {
  return (
    <div>
      <span
        className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${STYLE[health.status]}`}
        title={compact ? health.reasons.join("\n") : undefined}
      >
        {LABEL[health.status]}
      </span>
      {!compact && health.reasons.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">
          {health.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
