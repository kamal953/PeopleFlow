import { useEffect, useState } from "react";
import { currentUser, setUnauthorizedHandler, token, type User } from "./api/client";
import AppShell, { type NavTarget } from "./components/AppShell";
import DashboardPage from "./pages/DashboardPage";
import InitiativePage from "./pages/InitiativePage";
import LoginPage from "./pages/LoginPage";
import PortfolioPage from "./pages/PortfolioPage";
import ReportPage from "./pages/ReportPage";
import WorkPage from "./pages/WorkPage";

// Navigation is a small stack of views: the nav bar resets it, opening a
// detail pushes onto it, and "Back" pops it.
type View =
  | { page: "work" }
  | { page: "dashboard" }
  | { page: "portfolio" }
  | { page: "initiative"; id: number }
  | { page: "report"; id: number };

const HOME: View[] = [{ page: "work" }];

export default function App() {
  const [me, setMe] = useState<User | null>(() => (token.get() ? currentUser.get() : null));
  const [stack, setStack] = useState<View[]>(HOME);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setMe(null);
      setStack(HOME);
    });
  }, []);

  if (!me) {
    return (
      <LoginPage
        onSignedIn={(user) => {
          currentUser.set(user);
          setMe(user);
          setStack(HOME);
        }}
      />
    );
  }

  const view = stack[stack.length - 1];
  const push = (next: View) => setStack((s) => [...s, next]);
  const navigate = (target: NavTarget) => setStack([{ page: target }]);
  const back = stack.length > 1 ? () => setStack((s) => s.slice(0, -1)) : undefined;
  const active: NavTarget | null =
    view.page === "work" || view.page === "dashboard" || view.page === "portfolio" ? view.page : null;

  return (
    <AppShell
      me={me}
      active={active}
      showSampleBadge={view.page !== "dashboard" && view.page !== "report" && view.page !== "portfolio"}
      onNavigate={navigate}
      onSignOut={() => {
        token.clear();
        setMe(null);
        setStack(HOME);
      }}
      onBack={back}
    >
      {view.page === "work" && <WorkPage key="work" me={me} onOpenInitiative={(id) => push({ page: "initiative", id })} />}
      {view.page === "dashboard" && (
        <DashboardPage
          key="dashboard"
          onOpenInitiative={(id) => push({ page: "initiative", id })}
          onOpenReport={(id) => push({ page: "report", id })}
        />
      )}
      {view.page === "portfolio" && (
        <PortfolioPage key="portfolio" onOpenInitiative={(id) => push({ page: "initiative", id })} />
      )}
      {view.page === "initiative" && (
        <InitiativePage
          key={`initiative-${view.id}`}
          initiativeId={view.id}
          me={me}
          onOpenReport={() => push({ page: "report", id: view.id })}
        />
      )}
      {view.page === "report" && <ReportPage key={`report-${view.id}`} initiativeId={view.id} />}
    </AppShell>
  );
}
