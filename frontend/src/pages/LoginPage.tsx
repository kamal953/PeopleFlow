import { type FormEvent, useRef, useState } from "react";
import { api, ApiError, token, type User } from "../api/client";
import SampleDataBadge from "../components/SampleDataBadge";
import { ErrorText, Field, ui } from "../components/ui";
import { DEMO_ACCOUNTS, DEMO_PASSWORD, type DemoAccount } from "../demo";

function AccountButton({ account: a, selected, onPick }: { account: DemoAccount; selected: boolean; onPick: (email: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onPick(a.email)}
      aria-pressed={selected}
      className={`h-full w-full rounded-md border bg-white px-3 py-2 text-left hover:border-slate-400 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 ${
        selected ? "border-slate-900 ring-1 ring-slate-900" : "border-slate-200"
      }`}
    >
      <span className="flex items-baseline justify-between gap-2">
        <span className="font-medium text-slate-900">{a.department ? `${a.name} (${a.department})` : a.name}</span>
        <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{a.designation}</span>
      </span>
      <span className="mt-0.5 block truncate font-mono text-xs text-slate-600">{a.email}</span>
      <span className="mt-0.5 block text-xs text-slate-500">{a.note}</span>
    </button>
  );
}

export default function LoginPage({ onSignedIn }: { onSignedIn: (user: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);
  const submitRef = useRef<HTMLButtonElement>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.login(email, password);
      token.set(result.access_token);
      onSignedIn(result.user);
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  function pick(address: string) {
    setEmail(address);
    setError(null);
    if (DEMO_PASSWORD) {
      setPassword(DEMO_PASSWORD);
      submitRef.current?.focus(); // Enter now signs in
    } else {
      passwordRef.current?.focus();
    }
  }

  // One labelled row per department (manager beside employee), HR first, the other organization last.
  const groups: [string, DemoAccount[]][] = [];
  for (const a of DEMO_ACCOUNTS) {
    const label = a.otherOrganization ? "Other organization" : (a.department ?? "HR");
    const group = groups.find(([l]) => l === label);
    if (group) group[1].push(a);
    else groups.push([label, [a]]);
  }

  return (
    <main className="mx-auto grid min-h-screen max-w-6xl items-start gap-6 px-4 py-10 lg:grid-cols-[22rem_1fr] lg:gap-10 lg:py-16">
      <div className="space-y-4 lg:sticky lg:top-16">
        <div className="text-center lg:text-left">
          <h1 className="text-3xl font-semibold tracking-tight text-slate-900">PeopleFlow</h1>
          <p className="mt-1 text-sm text-slate-600">Cross-department initiatives and employee development</p>
          <div className="mt-3"><SampleDataBadge /></div>
        </div>

        <form onSubmit={handleSubmit} className={`${ui.card} space-y-4 p-6`}>
          <Field label="Email">
            <input
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={`${ui.input} w-full`}
            />
          </Field>
          <Field label="Password">
            <input
              ref={passwordRef}
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`${ui.input} w-full`}
            />
          </Field>
          <ErrorText message={error} />
          <button ref={submitRef} type="submit" disabled={busy} className={`${ui.primary} w-full`}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>

      <section aria-labelledby="demo-accounts" className={`${ui.card} p-4 sm:p-5`}>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="demo-accounts" className="text-base font-semibold text-slate-900">Demo accounts</h2>
          {DEMO_PASSWORD ? (
            <p className="text-sm text-slate-700">
              Password for every account:{" "}
              <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-900">{DEMO_PASSWORD}</code>
            </p>
          ) : (
            <p className="text-xs text-slate-500">All accounts share the demo password.</p>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Every person in the demo, as Name (Department) and designation. Pick one to fill in the sign-in form.
        </p>
        <div className="mt-3 space-y-3">
          {groups.map(([label, list]) => (
            <div key={label}>
              <p className={ui.label}>{label}</p>
              <ul className="mt-1 grid gap-2 sm:grid-cols-2">
                {list.map((a) => (
                  <li key={a.email}>
                    <AccountButton account={a} selected={email === a.email} onPick={pick} />
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
