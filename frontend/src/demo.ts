// Demo helpers for the sample-data site.
//
// DEMO_ACCOUNTS mirrors the seed data (backend/app/seed.py and
// backend/app/seed_scenarios.py) so the login page can list every demo person;
// keep them in step. The demo password is never compiled into the frontend or
// shown on the page: it is shared with each visitor separately.

export type DemoAccount = {
  name: string;
  department: string | null;
  designation: "HR" | "Manager" | "Employee";
  email: string;
  note: string;
  otherOrganization?: boolean;
  /** Organization C: templates and five sample initiatives with planted problems. */
  scenarioOrganization?: boolean;
};

const scenario = (
  name: string,
  department: string | null,
  designation: DemoAccount["designation"],
  email: string,
  note: string,
): DemoAccount => ({ name, department, designation, email, note, scenarioOrganization: true });

// Ordered like the handoff chain: HR, then Sales → Pre-sales → Product → Onboarding.
export const DEMO_ACCOUNTS: DemoAccount[] = [
  { name: "Avery Hart", department: null, designation: "HR", email: "hr@org-a.example",
    note: "HR dashboard and reports; creates initiatives and nominates people" },
  { name: "Maya Lopez", department: "Sales", designation: "Manager", email: "sales.manager@org-a.example",
    note: "Sam's manager: reviews his contribution" },
  { name: "Sam Patel", department: "Sales", designation: "Employee", email: "sales.employee@org-a.example",
    note: "Finished the Sales task; writes a reflection" },
  { name: "Daniel Kim", department: "Pre-sales", designation: "Manager", email: "presales.manager@org-a.example",
    note: "Priya's manager; resolves blockers sent to Pre-sales" },
  { name: "Priya Shah", department: "Pre-sales", designation: "Employee", email: "presales.employee@org-a.example",
    note: "Finished the Pre-sales task" },
  { name: "Elena Rossi", department: "Product", designation: "Manager", email: "product.manager@org-a.example",
    note: "Tom's manager; not in the initiative yet, so nominate her" },
  { name: "Tom Becker", department: "Product", designation: "Employee", email: "product.employee@org-a.example",
    note: "Gives the Product → Onboarding handoff" },
  { name: "Grace Okafor", department: "Onboarding", designation: "Manager", email: "onboarding.manager@org-a.example",
    note: "Owns the demo initiative; Leo's manager" },
  { name: "Leo Martin", department: "Onboarding", designation: "Employee", email: "onboarding.employee@org-a.example",
    note: "Receives Tom's handoff, then runs the kickoff" },
  // Organization C, the scenario organization (Phase 1).
  scenario("Riley Shah", null, "HR", "hr@org-c.example",
    "Portfolio of five sample initiatives with planted problems; creates initiatives from templates"),
  scenario("Nadia Rahman", "Account Management", "Manager", "accountmgmt.manager@org-c.example",
    "Owns the courier rollout; Arjun's manager"),
  scenario("Arjun Mehta", "Account Management", "Employee", "accountmgmt.employee@org-c.example",
    "Handed over the signed scope in both warehouse go-lives"),
  scenario("Kofi Mensah", "Implementation", "Manager", "implementation.manager@org-c.example",
    "Owns both warehouse go-lives; Ishita's manager"),
  scenario("Ishita Rao", "Implementation", "Employee", "implementation.employee@org-c.example",
    "Gives Client Alpha's handoff to Integration, returned twice"),
  scenario("Lena Fischer", "Integration", "Manager", "integration.manager@org-c.example",
    "Owns the marketplace rollout; the Portfolio shows two initiatives waiting on Integration"),
  scenario("Vikram Nair", "Integration", "Employee", "integration.employee@org-c.example",
    "Works in all five sample initiatives, 6 hours a week in each"),
  scenario("Tomas Silva", "Warehouse Operations", "Manager", "warehouseops.manager@org-c.example",
    "Owns the dispatch SLA initiative, which is on track"),
  scenario("Meera Joshi", "Warehouse Operations", "Employee", "warehouseops.employee@org-c.example",
    "The courier rollout's live-order test is blocked, waiting on Integration"),
  scenario("Hana Sato", "Training", "Manager", "training.manager@org-c.example",
    "Rohan's manager; the Portfolio shows only items that involve Training"),
  scenario("Rohan Das", "Training", "Employee", "training.employee@org-c.example",
    "Client Beta's training task is blocked, waiting on Integration"),
  { name: "Jordan Blake", department: null, designation: "HR", email: "hr@org-b.example",
    note: "Another organization: sees none of Organization A's data", otherOrganization: true },
];
