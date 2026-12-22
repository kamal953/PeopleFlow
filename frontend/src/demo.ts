// Demo helpers for the sample-data site.
//
// DEMO_ACCOUNTS mirrors the seed data (backend/app/seed.py) so the login page can
// list every demo person; keep the two in step. The password, and the sign-in
// emails shown next to names inside the app, appear only in builds made with
// VITE_DEMO_PASSWORD. Leave it unset for anything that is not sample data.

export const DEMO_PASSWORD: string = (import.meta.env.VITE_DEMO_PASSWORD as string | undefined) ?? "";
export const DEMO_MODE = DEMO_PASSWORD !== "";

export type DemoAccount = {
  name: string;
  department: string | null;
  designation: "HR" | "Manager" | "Employee";
  email: string;
  note: string;
  otherOrganization?: boolean;
};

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
  { name: "Jordan Blake", department: null, designation: "HR", email: "hr@org-b.example",
    note: "Another organization: sees none of Organization A's data", otherOrganization: true },
];

const EMAIL_BY_NAME = new Map(DEMO_ACCOUNTS.map((a) => [a.name, a.email]));

/** The demo sign-in email for a person, shown next to names on the demo site only. */
export function demoEmail(name: string): string | undefined {
  return DEMO_MODE ? EMAIL_BY_NAME.get(name) : undefined;
}
