// API client: bearer token, JSON, and idempotency keys.
//
// Idempotency: every user action gets one key. The same key is reused when
// the request is retried after a network failure (automatically, or when the
// user clicks again). Once the server has answered (success or error) the key
// is discarded: a failed request was rolled back, so a fresh attempt is a new
// action.

const BASE = `${(import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "")}/api/v1`;
const TOKEN_KEY = "peopleflow_token";

export type User = {
  id: number;
  name: string;
  email: string;
  role: "hr" | "manager" | "employee";
  department_id: number | null;
};
export type PersonRef = { id: number; name: string };
export type TaskRef = { id: number; title: string; status: string; due_date: string };
export type HandoffEvent = {
  id: number;
  action: "submit" | "accept" | "return";
  reason: string | null;
  actor: PersonRef;
  created_at: string;
};
export type Handoff = {
  id: number;
  status: "draft" | "submitted" | "returned" | "accepted";
  criteria: string;
  due_date: string;
  initiative: { id: number; title: string };
  giver: PersonRef;
  receiver: PersonRef;
  giver_task: TaskRef;
  receiver_task: TaskRef;
  events: HandoffEvent[];
};
export type WorkTask = {
  id: number;
  title: string;
  status: string;
  due_date: string;
  initiative: { id: number; title: string };
};
export type DepartmentRef = { id: number; name: string };
export type Blocker = {
  id: number;
  task: { id: number; title: string; status: string };
  initiative: { id: number; title: string };
  raised_by: PersonRef;
  resolver_department: DepartmentRef;
  description: string;
  created_at: string;
  resolved_at: string | null;
  resolution_note: string | null;
};
export type ParticipationStatus = "nominated" | "accepted" | "declined" | "completed";
export type Participation = {
  id: number;
  initiative: { id: number; title: string };
  user: PersonRef;
  department: DepartmentRef | null;
  role_title: string;
  hours_per_week: number;
  status: ParticipationStatus;
  decline_reason: string | null;
};
export type ParticipationAction = "accept" | "decline" | "reopen" | "complete";
export type SkillRef = { id: number; name: string };
export type TaskBrief = { id: number; title: string };
export type SkillEvidence = {
  id: number;
  skill: SkillRef;
  task: TaskBrief;
  source: "self_reported" | "manager_confirmed";
  confirmed_by: PersonRef | null;
};
/** Reflection and review text is present only for the employee, their manager and HR. */
export type DevelopmentRecord = {
  participation: Participation;
  text_visible: boolean;
  reflection_submitted: boolean;
  review_status: "reviewed" | "not reviewed";
  reflection: { learned: string; wants_to_develop: string; created_at: string } | null;
  review: { reviewer: PersonRef; comment: string; created_at: string } | null;
  skills: SkillEvidence[];
  completed_tasks: TaskBrief[];
};
export type SkillClaim = { skill_id: number; task_id: number };
export type Work = {
  user: User;
  tasks: WorkTask[];
  handoffs: Handoff[];
  blockers_to_resolve: Blocker[];
  nominations: Participation[];
  development: DevelopmentRecord[];
  team_development: DevelopmentRecord[];
};
export type Ratio = { numerator: number; denominator: number; rate: number | null };
export type TaskMetrics = { total: number; completed: number; on_time_completion: Ratio; delayed: Task[] };
export type HandoffMetrics = {
  total: number;
  accepted: number;
  pending: Handoff[];
  stalled: { handoff: Handoff; reason: string }[];
  return_events: number;
  unaccepted_with_return: number;
};
export type BlockerMetrics = {
  total: number;
  resolved: number;
  open: Blocker[];
  average_resolution_hours: number | null;
};
export type ParticipationMetrics = { participating: number; completed: number; feedback_completion: Ratio };
export type SkillsDocumented = { count: number; skills: SkillRef[] };
export type HrDashboard = {
  label: string;
  initiative_completion: Ratio;
  initiatives: (InitiativeSummary & { health: Health; tasks_total: number; tasks_completed: number })[];
  tasks: TaskMetrics;
  handoffs: HandoffMetrics;
  blockers: BlockerMetrics;
  participation: ParticipationMetrics;
  skills_documented: SkillsDocumented;
};
export type InitiativeReport = {
  label: string;
  initiative: InitiativeSummary & {
    objective: string;
    success_measure: string;
    completed_at: string | null;
    outcome_note: string | null;
    sponsor: PersonRef | null;
  };
  health: Health;
  tasks: TaskMetrics;
  handoffs: HandoffMetrics;
  blockers: BlockerMetrics;
  participation: ParticipationMetrics;
  skills_documented: SkillsDocumented;
  development: DevelopmentRecord[];
};
export type DirectoryUser = {
  id: number;
  name: string;
  role: User["role"];
  department_id: number | null;
  manager_id: number | null;
};
export type Directory = { departments: DepartmentRef[]; users: DirectoryUser[]; skills: SkillRef[] };
/** Without a template: department_ids. With one: template_version_id and
 *  department_map (template role -> department id), optionally start_date. */
export type NewInitiative = {
  title: string;
  objective: string;
  success_measure: string;
  owner_id: number;
  sponsor_id?: number;
  due_date: string;
  department_ids?: number[];
  template_version_id?: number;
  department_map?: Record<string, number>;
  start_date?: string;
};
export type TemplateStep = {
  id: number;
  position: number;
  department_role: string;
  title: string;
  due_offset_days: number;
};
export type TemplateLink = {
  id: number;
  predecessor_template_task_id: number;
  successor_template_task_id: number;
  criteria: string;
};
export type TemplateVersion = {
  id: number;
  version: number;
  roles: string[];
  steps: TemplateStep[];
  links: TemplateLink[];
};
export type Template = { id: number; name: string; description: string; versions: TemplateVersion[] };
export type PlannedLinkStatus = "created" | "not_possible" | "needs_assignees" | "ready";
export type PlannedLink = {
  predecessor_task_id: number;
  successor_task_id: number;
  criteria: string;
  due_date: string;
  status: PlannedLinkStatus;
  reason: "initiative_completed" | "predecessor_completed" | "successor_started" | "would_cycle" | null;
};

// GET /portfolio (Phase 1): findings across active initiatives, computed on request.
// HR and managers get different shapes; `view` tells them apart. A manager's
// response has no field for the other department's task titles or for free text.
export type InitiativeRef = { id: number; title: string };
export type CommittedHours = {
  person: PersonRef;
  department: DepartmentRef | null;
  hours_per_week: number;
  initiatives: { initiative: InitiativeRef; hours_per_week: number }[];
};
export type DepartmentWaiting = {
  department: DepartmentRef;
  open_blockers: number;
  initiatives: number;
  shared: boolean;
  blockers: {
    blocker_id: number;
    initiative: InitiativeRef;
    task: TaskBrief;
    task_department: DepartmentRef;
    task_status: string;
    days_open: number;
  }[];
};
export type ReturnPairCounts = {
  giver_department: DepartmentRef;
  receiver_department: DepartmentRef;
  return_events: number;
  handoffs_returned: number;
  handoffs_unaccepted: number;
};
export type PortfolioOverdueHandoff = {
  handoff_id: number;
  initiative: InitiativeRef;
  giver_department: DepartmentRef;
  giver_task: TaskBrief;
  receiver_department: DepartmentRef;
  receiver_task: TaskBrief;
  days_overdue: number;
  successor_overdue: boolean;
};
export type TemplateStepRef = { position: number; title: string; department_role: string };
export type TemplateStepsFinding = {
  template: string;
  version: number;
  initiatives: InitiativeRef[];
  links: {
    from_step: TemplateStepRef;
    to_step: TemplateStepRef;
    initiatives_created: number;
    handoffs_returned: number;
    return_events: number;
    overdue_now: number;
  }[];
  steps: { step: TemplateStepRef; tasks_overdue_now: number; tasks_completed_late: number }[];
};
export type HrPortfolio = {
  label: "Sample data";
  view: "hr";
  waiting_on_departments: DepartmentWaiting[];
  repeated_returns: (ReturnPairCounts & { initiatives: InitiativeRef[] })[];
  overdue_handoffs: PortfolioOverdueHandoff[];
  template_steps: TemplateStepsFinding[];
  committed_hours: CommittedHours[];
  interventions: HrIntervention[];
};
export type ManagerPortfolio = {
  label: "Sample data";
  view: "manager";
  department: DepartmentRef | null;
  waiting_on_you_summary: { open_blockers: number; initiatives: number; shared: boolean };
  waiting_on_you: { blocker_id: number; initiative: InitiativeRef; task_department: DepartmentRef; task_status: string; days_open: number }[];
  your_tasks_waiting: {
    blocker_id: number;
    initiative: InitiativeRef;
    task: TaskBrief;
    task_status: string;
    resolver_department: DepartmentRef;
    days_open: number;
  }[];
  return_pairs: ReturnPairCounts[];
  overdue_handoffs: {
    handoff_id: number;
    initiative: InitiativeRef;
    side: "giver" | "receiver";
    your_task: TaskBrief;
    other_department: DepartmentRef;
    days_overdue: number;
    successor_overdue: boolean;
  }[];
  committed_hours: CommittedHours[];
  interventions: ManagerIntervention[];
};
export type Portfolio = HrPortfolio | ManagerPortfolio;

// Phase 2 interventions. Outcomes are computed by the server from recorded
// transitions on every request; `days` is whole days, rounded down.
export type InterventionAction = "note" | "escalate" | "edit_handoff";
export type InterventionOutcome = {
  status: "open" | "resolved" | "unaccepted" | "accepted";
  days: number;
  overdue: boolean | null;
};
type InterventionBase = {
  id: number;
  action: InterventionAction;
  handoff_id: number | null;
  blocker_id: number | null;
  created_at: string;
  outcome: InterventionOutcome;
};
/** HR, the owner and the author get "full"; other readers get "limited" (no note, author or previous values). */
export type InitiativeIntervention =
  | (InterventionBase & { detail: "limited" })
  | (InterventionBase & {
      detail: "full";
      actor: PersonRef;
      actor_label: string;
      note: string | null;
      previous_criteria: string | null;
      previous_due_date: string | null;
    });
export type HrIntervention = {
  id: number;
  action: InterventionAction;
  created_at: string;
  initiative: InitiativeRef;
  target: {
    kind: "blocker" | "handoff";
    id: number;
    task: TaskBrief | null;
    task_department: DepartmentRef | null;
    resolver_department: DepartmentRef | null;
    giver_department: DepartmentRef | null;
    giver_task: TaskBrief | null;
    receiver_department: DepartmentRef | null;
    receiver_task: TaskBrief | null;
  };
  actor: PersonRef;
  actor_label: string;
  note: string | null;
  previous_criteria: string | null;
  previous_due_date: string | null;
  outcome: InterventionOutcome;
};
type ManagerInterventionBase = {
  id: number;
  action: InterventionAction;
  created_at: string;
  initiative: InitiativeRef;
  /** Department names, and the title of your own department's task only. */
  target: {
    kind: "blocker" | "handoff";
    id: number;
    task_department: DepartmentRef | null;
    resolver_department: DepartmentRef | null;
    giver_department: DepartmentRef | null;
    receiver_department: DepartmentRef | null;
    your_task: TaskBrief | null;
  };
  actor_label: string;
  outcome: InterventionOutcome;
};
/** "own": your interventions, in full. "other": no note and no name. */
export type ManagerIntervention =
  | (ManagerInterventionBase & {
      detail: "own";
      note: string | null;
      previous_criteria: string | null;
      previous_due_date: string | null;
    })
  | (ManagerInterventionBase & { detail: "other" });
export type NewIntervention = {
  action: InterventionAction;
  blocker_id?: number;
  handoff_id?: number;
  /** Required for note and escalate; optional for edit_handoff. */
  note?: string;
  /** edit_handoff only: send the fields that change. */
  criteria?: string;
  due_date?: string;
};
/** recipient_user_ids and recipients come with escalations only. Nothing here means delivered. */
export type CreatedIntervention = InitiativeIntervention & {
  recipient_user_ids?: number[];
  recipients?: "managers" | "none";
};

export type NewParticipation = { user_id: number; role_title: string; hours_per_week: number };
export type HandoffAction = "submit" | "accept" | "return";
export type TaskAction = "start" | "complete";

export type Task = {
  id: number;
  initiative_id: number;
  title: string;
  status: "not_started" | "in_progress" | "blocked" | "completed";
  due_date: string;
  completed_at: string | null;
  department: DepartmentRef;
  assignee: PersonRef | null;
};
export type InitiativeSummary = {
  id: number;
  title: string;
  status: string;
  due_date: string;
  owner: PersonRef;
};
export type Health = { status: "on_track" | "at_risk" | "stalled"; reasons: string[] };
/** HR and the owner see every participation; others see accepted and completed. */
export type Participant = Participation;
export type DependencyLink = {
  id: number;
  predecessor_task_id: number;
  successor_task_id: number;
  handoff_id: number | null;
};
export type InitiativeDetail = InitiativeSummary & {
  objective: string;
  success_measure: string;
  completed_at: string | null;
  outcome_note: string | null;
  sponsor: PersonRef | null;
  departments: DepartmentRef[];
  participants: Participant[];
  tasks: Task[];
  dependencies: DependencyLink[];
  handoffs: Handoff[];
  blockers: Blocker[];
  health: Health;
  /** Null, and no planned links, for initiatives created without a template. */
  template: { name: string; version: number } | null;
  planned_links: PlannedLink[];
  interventions: InitiativeIntervention[];
};
export type NewTask = {
  title: string;
  department_id: number;
  due_date: string;
  assignee_id?: number;
};
export type NewDependency = {
  predecessor_task_id: number;
  successor_task_id: number;
  criteria?: string;
  due_date?: string;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}
export class NetworkError extends Error {}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

const USER_KEY = "peopleflow_user";

export const token = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (value: string) => sessionStorage.setItem(TOKEN_KEY, value),
  clear: () => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
  },
};

/** The signed-in user, kept next to the token so the app shell can show who is signed in. */
export const currentUser = {
  get: (): User | null => {
    try {
      const raw = sessionStorage.getItem(USER_KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  },
  set: (user: User) => sessionStorage.setItem(USER_KEY, JSON.stringify(user)),
};

export function newIdempotencyKey(): string {
  // crypto.randomUUID needs a secure context; getRandomValues works everywhere.
  if (typeof crypto.randomUUID === "function" && window.isSecureContext) {
    return crypto.randomUUID();
  }
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => (d as { msg?: string }).msg ?? "Invalid request").join("; ");
  }
  return `Request failed (${status})`;
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  idempotencyKey?: string,
): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const current = token.get();
  if (current) headers.Authorization = `Bearer ${current}`;
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;

  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new NetworkError("Could not reach the server. Try again.");
  }

  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && current) {
      token.clear();
      onUnauthorized();
    }
    throw new ApiError(response.status, errorMessage(data, response.status));
  }
  return data as T;
}

/** POST/PATCH/PUT with one idempotency key, retried on network failure. */
async function mutate<T>(method: string, path: string, body: unknown, key: string): Promise<T> {
  const attempts = 3;
  for (let attempt = 1; ; attempt++) {
    try {
      return await request<T>(method, path, body, key);
    } catch (error) {
      if (!(error instanceof NetworkError) || attempt >= attempts) throw error;
      await new Promise((resolve) => setTimeout(resolve, 400 * attempt));
    }
  }
}

/** Keeps one key per pending user action so manual retries reuse it. */
export class ActionKeys {
  private keys = new Map<string, string>();
  keyFor(signature: string): string {
    let key = this.keys.get(signature);
    if (!key) {
      key = newIdempotencyKey();
      this.keys.set(signature, key);
    }
    return key;
  }
  settle(signature: string) {
    this.keys.delete(signature);
  }
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("POST", "/auth/login", { email, password }),
  myWork: () => request<Work>("GET", "/me/work"),
  handoffEvent: (handoffId: number, action: HandoffAction, reason: string | undefined, key: string) =>
    mutate<Handoff>(
      "POST",
      `/handoffs/${handoffId}/events`,
      reason === undefined ? { action } : { action, reason },
      key,
    ),
  listInitiatives: () => request<InitiativeSummary[]>("GET", "/initiatives"),
  getInitiative: (id: number) => request<InitiativeDetail>("GET", `/initiatives/${id}`),
  createTask: (initiativeId: number, body: NewTask, key: string) =>
    mutate<Task>("POST", `/initiatives/${initiativeId}/tasks`, body, key),
  taskAction: (taskId: number, action: TaskAction, key: string) =>
    mutate<Task>("PATCH", `/tasks/${taskId}`, { action }, key),
  assignTask: (taskId: number, assigneeId: number, key: string) =>
    mutate<Task>("PATCH", `/tasks/${taskId}`, { action: "assign", assignee_id: assigneeId }, key),
  createDependency: (body: NewDependency, key: string) =>
    mutate<unknown>("POST", "/dependencies", body, key),
  reportBlocker: (taskId: number, resolverDepartmentId: number, description: string, key: string) =>
    mutate<Blocker>(
      "POST",
      `/tasks/${taskId}/blockers`,
      { resolver_department_id: resolverDepartmentId, description },
      key,
    ),
  resolveBlocker: (blockerId: number, note: string, key: string) =>
    mutate<Blocker>("PATCH", `/blockers/${blockerId}`, { action: "resolve", resolution_note: note }, key),
  getDirectory: () => request<Directory>("GET", "/directory"),
  listTemplates: () => request<Template[]>("GET", "/templates"),
  createInitiative: (body: NewInitiative, key: string) =>
    mutate<InitiativeDetail>("POST", "/initiatives", body, key),
  completeInitiative: (initiativeId: number, outcomeNote: string, key: string) =>
    mutate<InitiativeDetail>(
      "PATCH",
      `/initiatives/${initiativeId}`,
      { action: "complete", outcome_note: outcomeNote },
      key,
    ),
  nominate: (initiativeId: number, body: NewParticipation, key: string) =>
    mutate<Participation>("POST", `/initiatives/${initiativeId}/participations`, body, key),
  participationAction: (
    participationId: number,
    action: ParticipationAction,
    declineReason: string | undefined,
    key: string,
  ) =>
    mutate<Participation>(
      "PATCH",
      `/participations/${participationId}`,
      declineReason === undefined ? { action } : { action, decline_reason: declineReason },
      key,
    ),
  submitReflection: (
    participationId: number,
    body: { learned: string; wants_to_develop: string; skills: SkillClaim[] },
    key: string,
  ) => mutate<DevelopmentRecord>("POST", `/participations/${participationId}/reflection`, body, key),
  submitReview: (
    participationId: number,
    body: { comment: string; confirm_evidence_ids: number[]; skills: SkillClaim[] },
    key: string,
  ) => mutate<DevelopmentRecord>("POST", `/participations/${participationId}/review`, body, key),
  getDashboard: () => request<HrDashboard>("GET", "/dashboard/hr"),
  getReport: (initiativeId: number) => request<InitiativeReport>("GET", `/initiatives/${initiativeId}/report`),
  getPortfolio: () => request<Portfolio>("GET", "/portfolio"),
  createIntervention: (initiativeId: number, body: NewIntervention, key: string) =>
    mutate<CreatedIntervention>("POST", `/initiatives/${initiativeId}/interventions`, body, key),
};
