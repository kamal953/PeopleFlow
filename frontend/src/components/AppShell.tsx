import type { ReactNode } from "react";
import type { User } from "../api/client";
import SampleDataBadge from "./SampleDataBadge";
import Toaster from "./Toaster";
import { ui } from "./ui";

export type NavTarget = "work" | "dashboard" | "portfolio";

const ROLE_LABEL: Record<User["role"], string> = { hr: "HR", manager: "Manager", employee: "Employee" };

type Props = {
  me: User;
  active: NavTarget | null;
  /** Dashboards and reports carry their own "Sample data" label next to the title. */
  showSampleBadge: boolean;
  onNavigate: (target: NavTarget) => void;
  onSignOut: () => void;
  onBack?: () => void;
  children: ReactNode;
};

export default function AppShell({ me, active, showSampleBadge, onNavigate, onSignOut, onBack, children }: Props) {
  const link = (target: NavTarget, label: string) => (
    <button
      onClick={() => onNavigate(target)}
      aria-current={active === target ? "page" : undefined}
      className={`rounded-md px-3 py-1.5 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 ${
        active === target ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <button
            onClick={() => onNavigate("work")}
            className="text-lg font-semibold tracking-tight text-slate-900 focus:outline-none focus-visible:underline"
          >
            PeopleFlow
          </button>
          <nav aria-label="Main" className="flex items-center gap-1">
            {link("work", "My work")}
            {me.role === "hr" && link("dashboard", "HR dashboard")}
            {(me.role === "hr" || me.role === "manager") && link("portfolio", "Portfolio")}
          </nav>
          <div className="ml-auto flex flex-wrap items-center gap-3">
            {showSampleBadge && <SampleDataBadge />}
            <p className="text-right text-sm leading-tight">
              <span className="block font-medium text-slate-900">{me.name}</span>
              <span className="block text-xs text-slate-500">{ROLE_LABEL[me.role]}</span>
            </p>
            <button onClick={onSignOut} className={ui.secondary}>Sign out</button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:py-8">
        {onBack && (
          <button onClick={onBack} className="mb-4 text-sm text-slate-600 hover:text-slate-900 hover:underline">
            ← Back
          </button>
        )}
        {children}
      </main>
      <Toaster />
    </div>
  );
}
