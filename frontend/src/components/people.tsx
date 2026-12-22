import type { DepartmentRef, DirectoryUser, Participant, User } from "../api/client";
import { demoEmail } from "../demo";

// One way to show a person in every picker: "Name (Department) · Designation",
// plus their sign-in email on the demo site.

export const DESIGNATION: Record<User["role"], string> = { hr: "HR", manager: "Manager", employee: "Employee" };

export function personLabel(name: string, department?: string | null, designation?: string): string {
  const parts = [department ? `${name} (${department})` : name];
  if (designation) parts.push(designation);
  const email = demoEmail(name);
  if (email) parts.push(email);
  return parts.join(" · ");
}

export function participantLabel(p: Participant): string {
  return personLabel(p.user.name, p.department?.name ?? null);
}

const GROUP_RANK = (group: string) => (group === "HR" ? 0 : group === "No department" ? 2 : 1);
const ROLE_RANK: Record<User["role"], number> = { hr: 0, manager: 1, employee: 2 };

/** <option>s for a person picker, grouped by department (managers first) so names are quick to find. */
export function PersonOptions({ users, departments }: { users: DirectoryUser[]; departments: DepartmentRef[] }) {
  const departmentName = (id: number | null) => departments.find((d) => d.id === id)?.name ?? null;
  const groups = new Map<string, DirectoryUser[]>();
  for (const u of users) {
    const group = departmentName(u.department_id) ?? (u.role === "hr" ? "HR" : "No department");
    groups.set(group, [...(groups.get(group) ?? []), u]);
  }
  const order = [...groups.keys()].sort((a, b) => GROUP_RANK(a) - GROUP_RANK(b) || a.localeCompare(b));
  return (
    <>
      {order.map((group) => (
        <optgroup key={group} label={group}>
          {[...groups.get(group)!]
            .sort((a, b) => ROLE_RANK[a.role] - ROLE_RANK[b.role] || a.name.localeCompare(b.name))
            .map((u) => (
              <option key={u.id} value={u.id}>
                {personLabel(u.name, departmentName(u.department_id), DESIGNATION[u.role])}
              </option>
            ))}
        </optgroup>
      ))}
    </>
  );
}
