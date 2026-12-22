import type { ReactNode } from "react";
import type { Ratio } from "../api/client";

// One set of controls and containers for every screen.

const BUTTON =
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50";

export const ui = {
  input:
    "rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none focus:ring-2 focus:ring-slate-200 disabled:bg-slate-50",
  primary: `${BUTTON} bg-slate-900 text-white hover:bg-slate-700`,
  secondary: `${BUTTON} border border-slate-300 bg-white text-slate-700 hover:bg-slate-50`,
  success: `${BUTTON} bg-green-700 text-white hover:bg-green-800`,
  danger: `${BUTTON} bg-red-700 text-white hover:bg-red-800`,
  dangerOutline: `${BUTTON} border border-red-400 bg-white text-red-700 hover:bg-red-50`,
  warnOutline: `${BUTTON} border border-orange-400 bg-white text-orange-700 hover:bg-orange-50`,
  link: "text-left text-sm font-medium text-slate-900 underline-offset-2 hover:underline focus:outline-none focus-visible:underline",
  card: "rounded-lg border border-slate-200 bg-white shadow-sm",
  label: "text-xs font-medium uppercase tracking-wide text-slate-500",
};

/** A form control with a visible label. The label wraps the control, so they are associated. */
export function Field({
  label,
  hint,
  className = "",
  children,
}: {
  label: string;
  hint?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <label className={`block space-y-1 ${className}`}>
      <span className="block text-xs font-medium text-slate-600">{label}</span>
      {children}
      {hint && <span className="block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export function PageHeader({
  title,
  subtitle,
  badge,
  actions,
}: {
  title: string;
  subtitle?: ReactNode;
  badge?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
          {badge}
        </div>
        {subtitle && <div className="mt-1 text-sm text-slate-600">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Section({
  title,
  count,
  actions,
  children,
}: {
  title: string;
  count?: number;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          {title}
          {count !== undefined && (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{count}</span>
          )}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-5 text-center text-sm text-slate-500">
      {children}
    </p>
  );
}

export function ErrorText({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
      {message}
    </p>
  );
}

/** A page-level load failure with a way to try again. */
export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="space-y-3 rounded-lg border border-red-200 bg-red-50 p-4">
      <p role="alert" className="text-sm text-red-800">{message}</p>
      <button onClick={onRetry} className={ui.secondary}>Try again</button>
    </div>
  );
}

/** Placeholder blocks while a page loads. */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="animate-pulse space-y-4 py-2">
      <span className="sr-only">{label}</span>
      <div className="h-7 w-1/3 rounded bg-slate-200" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-20 rounded-lg bg-slate-200" />
        ))}
      </div>
      <div className="h-40 rounded-lg bg-slate-200" />
    </div>
  );
}

export function Metric({ label, value, detail }: { label: string; value: ReactNode; detail?: ReactNode }) {
  return (
    <div className={`${ui.card} p-4`}>
      <p className={ui.label}>{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {detail && <p className="mt-0.5 text-xs text-slate-500">{detail}</p>}
    </div>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700">{children}</span>;
}

/** A ratio as a percentage, or "n/a" when nothing can be measured yet. */
export function percent(r: Ratio): string {
  return r.rate === null ? "n/a" : `${Math.round(r.rate * 100)}%`;
}

export function ratioDetail(r: Ratio, noun: string): string {
  return `${r.numerator} of ${r.denominator} ${noun}`;
}
