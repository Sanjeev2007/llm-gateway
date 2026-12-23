// Every call from the dashboard to the gateway. The login is an HttpOnly cookie, which the browser
// sends by itself, so the page never handles a token.

export interface Person {
  username: string;
  role: "admin" | "viewer";
  status: "waiting" | "approved" | "rejected" | "removed";
}

export type Me = Person & { company_name: string };

export type PersonDetails = Person & { email: string };

// Times are ISO texts with a time zone.
export interface PeopleLists {
  waiting: { username: string; email: string; signed_up_at: string }[];
  people: PersonDetails[];
  blocked: { username: string; email: string; blocked_by: string; blocked_at: string }[];
}

export interface AuditRecord {
  id: number;
  when: string;
  who: string | null; // null: the gateway did it
  kind: string;
  what: string;
  from: string | null;
  to: string | null;
}

export type PersonPageDetails = PersonDetails & {
  recent_changes?: Omit<AuditRecord, "kind">[]; // left out for a viewer
};

export interface AuditFilters {
  who?: string; // not given: anyone. Empty: the gateway.
  kind?: string;
  from?: string; // a date like 2026-12-23
  to?: string;
  before?: number; // the last record's id, for "Load more"
}

export interface AuditList {
  records: AuditRecord[];
  total: number;
}

export interface AuditChoices {
  who: string[];
  kinds: string[];
  gateway: boolean;
}

export type GatewayErrorType =
  | "bad_request"
  | "wrong_details"
  | "not_logged_in"
  | "logged_out"
  | "waiting"
  | "blocked"
  | "not_allowed"
  | "already_taken"
  | "not_found"
  | "out_of_date"
  | "last_admin"
  | "unreachable";

export class GatewayError extends Error {
  constructor(
    readonly type: GatewayErrorType,
    message: string,
    readonly status: number // 0 when no answer came at all
  ) {
    super(message);
  }
}

function unreachable(status: number) {
  return new GatewayError("unreachable", "Can't reach the gateway", status);
}

let loginEnded: ((refusal: GatewayError) => void) | undefined;

// While set, a call that finds the login has ended goes here and never answers, so that no page shows
// the refusal on its way to Login. whoAmI is left out: whoever asks it acts on the answer.
export function onLoginEnded(run: typeof loginEnded) {
  loginEnded = run;
}

async function callGateway<Answer>(method: "GET" | "POST", path: string, body?: object): Promise<Answer> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw unreachable(0);
  }
  if (res.status === 204) {
    return undefined as Answer;
  }
  const answer = await res.json().catch(() => undefined);
  if (res.ok && answer) {
    return answer;
  }
  const error = answer?.error;
  if (error?.type && error.message) {
    const refusal = new GatewayError(error.type, error.message, res.status);
    if (loginEnded && path !== "/api/me" && (refusal.type === "logged_out" || refusal.type === "not_logged_in")) {
      loginEnded(refusal);
      return new Promise<never>(() => {});
    }
    throw refusal;
  }
  throw unreachable(res.status);
}

export function signUp(username: string, password: string, email: string) {
  return callGateway<Person>("POST", "/api/sign-up", { username, password, email });
}

export function logIn(username: string, password: string) {
  return callGateway<Person>("POST", "/api/login", { username, password });
}

export function logOut() {
  return callGateway<void>("POST", "/api/logout");
}

export function whoAmI() {
  return callGateway<Me>("GET", "/api/me");
}

export function getPeople() {
  return callGateway<PeopleLists>("GET", "/api/people");
}

// A username may contain "/" or "?", so it is never part of an address's path.
export function getPerson(username: string) {
  return callGateway<PersonPageDetails>("GET", `/api/people/person?${new URLSearchParams({ username })}`);
}

export function approvePerson(username: string) {
  return callGateway<PersonDetails>("POST", "/api/people/approve", { username });
}

export function rejectPerson(username: string) {
  return callGateway<PersonDetails>("POST", "/api/people/reject", { username });
}

export function unblockPerson(username: string) {
  return callGateway<void>("POST", "/api/people/unblock", { username });
}

export function changeRole(username: string, role: Person["role"]) {
  return callGateway<PersonDetails>("POST", "/api/people/role", { username, role });
}

export function setPassword(username: string, password: string) {
  return callGateway<void>("POST", "/api/people/password", { username, password });
}

export function removePerson(username: string) {
  return callGateway<PersonDetails>("POST", "/api/people/remove", { username });
}

export function bringBackPerson(username: string) {
  return callGateway<PersonDetails>("POST", "/api/people/bring-back", { username });
}

export function getAudit({ who, kind, from, to, before }: AuditFilters = {}) {
  const query = new URLSearchParams();
  if (who !== undefined) query.set("who", who);
  if (kind) query.set("kind", kind);
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  if (before !== undefined) query.set("before", String(before));
  return callGateway<AuditList>("GET", query.size ? `/api/audit?${query}` : "/api/audit");
}

export function getAuditFilters() {
  return callGateway<AuditChoices>("GET", "/api/audit/filters");
}
