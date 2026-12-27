// Every call from the dashboard to the gateway. The login is an HttpOnly cookie, which the browser
// sends by itself, so the page never handles a token.

import type { Timeframe } from "./shared/TimeframePicker";

export interface Person {
  username: string;
  role: "admin" | "viewer";
  status: "waiting" | "approved" | "rejected" | "removed";
}

export type Me = Person & { company_name: string };

type PersonDetails = Person & { email: string };

// 50 rows of one list at a time.
interface PeoplePart<Row> {
  people: Row[];
  total: number; // all that match the search, also the ones not loaded yet
  more: boolean;
}

// Times are ISO texts with a time zone.
export interface PeopleLists {
  waiting: PeoplePart<{ username: string; email: string; signed_up_at: string }>;
  people: PeoplePart<PersonDetails>;
  blocked: PeoplePart<{ username: string; email: string; blocked_by: string | null; blocked_at: string | null }>;
}

// The People page: its lists, and how many are in each whatever is searched.
export interface PeopleAnswer extends PeopleLists {
  everyone: Record<keyof PeopleLists, number>;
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
  recent_changes: Omit<AuditRecord, "kind">[];
};

export interface AuditFilters extends Partial<Timeframe> {
  who?: string; // not given: anyone. Empty: the gateway.
  kind?: string;
  search?: string; // any part of "What"
  before?: number; // the last record's id, for "Load more"
}

interface AuditList {
  records: AuditRecord[];
  total: number;
  more: boolean; // older ones follow these
}

interface AuditChoices {
  who: string[];
  kinds: string[];
  gateway: boolean;
}

export type Provider = "openai" | "anthropic" | "northwind";

export type PriceList = "real" | "demo";

// Money is always a text with every decimal ("50.00", "0.0001024"), going in and out.
export interface Budget {
  provider: Provider;
  monthly_amount: string;
  alert_amount: string | null; // null: no alert
}

export interface Developer {
  id: number;
  name: string;
  email: string;
}

export interface NewApp {
  name: string;
  developers: Omit<Developer, "id">[];
  budgets: Budget[];
  requests_per_minute: number;
  tokens_per_minute: number;
  max_running: number;
}

export interface AppName {
  id: number;
  name: string;
}

export interface AppRow extends AppName {
  status: "active" | "unused" | "deleted";
  key_start: string | null; // like "gw_8f3k…", null when there's no key
  key_state: "none" | "working" | "cancelled";
  developers: number;
  found_by_developers: string[]; // those on it now that the search found it by
  requests_7d: number;
  spent: string;
  last_used: string | null; // null: never
}

// The column that the Apps list is sorted by, and which way.
export interface AppOrder {
  sort: "name" | "developers" | "requests" | "spent" | "last_used";
  order: "asc" | "desc";
}

interface AppList {
  price_list: PriceList;
  apps: AppRow[]; // 50 at a time, in the order asked for, deleted ones last
  more: boolean;
  of?: number; // kept to the Live map's "other busy apps": how many those are, whatever is searched
}

export interface AppBudget extends Budget {
  left: string; // all unspent money, so what's reserved is still in it
  reserved: string; // held by waiting requests
  in_warning: boolean; // left is at the alert amount or below, or its top-ups have stopped
  // Newest first. "ended": the month is over, so it's one of the past ones.
  months: { starts_on: string; added: string; spent: string; ended: boolean }[];
}

export interface AppDetails extends AppName {
  deleted: boolean;
  last_used: string | null;
  price_list: PriceList;
  // The two "last looked" fields are left out for a viewer, and null when nobody has looked.
  // `start` is null when the key can't be unlocked.
  key: { id: number; start: string | null; last_looked_at?: string | null; last_looked_by?: string | null } | null;
  // Newest first. Who and when are null for a key cancelled before there was an audit.
  cancelled_keys: { id: number; start: string | null; cancelled_by: string | null; cancelled_at: string | null }[];
  developers: Developer[];
  budgets: AppBudget[]; // openai, anthropic, northwind
  limits: AppLimits;
  default_model: string; // for a request that names none. It may have left the settings file since
}

// A model of the gateway's settings file.
export interface GatewayModel {
  name: string;
  provider: Provider;
}

export interface AppLimits {
  requests_per_minute: number;
  tokens_per_minute: number;
  max_running: number;
}

export interface KeyMatches {
  matches: { app_id: number; cancelled: boolean }[]; // one per key
  apps: AppRow[]; // the matched apps, also ones not loaded yet
}

export type FakeMode =
  | "normal"
  | "slow"
  | "never_starts"
  | "stops_halfway"
  | "error"
  | "too_many_requests"
  | "out_of_money"
  | "written_wrong";

export interface ProviderState {
  name: Provider;
  label: string;
  is_down: boolean;
  models: string[];
  mode: FakeMode | null; // null for a real provider
}

// A tile's twelve numbers, one for each equal part of the timeframe, oldest first. null: nothing to say.
export type Trend = (number | null)[];

// The first three follow the timeframe, and "before" is the period just as long before it. A tile is null without
// a request to say anything about.
export interface LiveMapTiles {
  requests_per_minute: { value: number; before: number | null; trend: Trend } | null;
  // value and before go from 0 to 1.
  answered: { value: number; before: number | null; refused: number; failed: number; trend: Trend } | null;
  reply_time: { p95_ms: number; before_p95_ms: number | null; median_ms: number; trend: Trend } | null;
  spent: { amount: string; budget: string }; // this month's, whatever the timeframe
}

// What the thickness of the Live map's bands stands for: monthly budgets, money spent, or requests.
export type Measure = "budget" | "spent" | "requests";

// An app's requests in the timeframe, on the Live map. Only on a map of money, each `amount` is there: here the app's
// budgets or what it spent, at the gateway that of all apps, and at a provider its part.
export interface AppTraffic {
  id: number;
  requests: number;
  refused: number;
  failed: number;
  amount?: string;
}

// Counted over the timeframe asked for, as of when it was asked. `running` is what runs at that moment.
export interface LiveMap {
  price_list: PriceList;
  tiles: LiveMapTiles;
  // The 20 biggest by the measure, equal ones by name. Before them the one asked for with `also`, and behind them up
  // to 10 that are blocked. Never a deleted one. `blocked` is why its newest request was refused, as the app got it.
  apps: (AppName & AppTraffic & { blocked: string | null })[];
  more_blocked: number; // how many blocked apps have no place in `apps`
  other_apps: AppTraffic[]; // every other app that has some of what's measured, biggest first. Never a deleted one
  other_apps_amount?: string; // theirs together
  // Made-up keys count too.
  gateway: { running: number; requests: number; refused: number; unknown_key: number; amount?: string };
  // Tries: one that's running is in neither. "down" is marked down by an admin, "failing" keeps failing by itself.
  providers: (ProviderState & {
    state: "up" | "down" | "failing";
    since: string | null; // when that state began. null: nothing saved says
    answered: number;
    failed: number;
    amount?: string;
  })[];
}

// A request that has ended. `providers` are those it went to, in order. app_id is null for an unknown key.
export interface NewRequest {
  code: string;
  app_id: number | null;
  providers: Provider[];
  status: Exclude<RequestStatus, "started">;
  no_dot?: true; // with a model picked, one that didn't go to it: only the numbers are read again
}

// `requests`: the 5 newest that ended since the question before, the oldest first. The next question goes on from
// `last` and `awaited`, the requests up to it that weren't over yet. The rest is as of now.
export interface MapNews {
  last: number;
  awaited: number[];
  requests: NewRequest[];
  blocked: { app_id: number; reason: string }[];
  providers: Record<Provider, LiveMap["providers"][number]["state"]>;
}

export type RequestStatus = "started" | "done" | "failed" | "refused";

export interface RequestRow {
  request_id: string;
  app: { name: string; deleted: boolean } | null; // null: unknown key
  status: RequestStatus;
  reason: string | null;
  backup: boolean;
  // Only for a request that named no model: the model of its last try, or else the app's default then (also when
  // that try wrote nothing: it has no model).
  default_model: string | null;
  tokens_in: number | null;
  tokens_out: number | null;
  real_cost: string | null;
  demo_cost: string | null;
  took_ms: number | null;
  sent_at: string;
}

// How many requests match the search and the status. Counting stops at 1,000: then it's "1,000+".
interface RequestCount {
  count: number;
  count_is_more: boolean;
}

// The count comes with the first page only, not with what "Load more" adds.
export interface RequestList extends Partial<RequestCount> {
  price_list: PriceList;
  more: boolean;
  requests: RequestRow[]; // 50 at a time, newest first
}

// The requests of one app or one provider. "none": of no app, or with no provider tried.
export type RequestFilter = { app: string } | { provider: string; model?: string };
export type Grouping = "app" | "provider" | "model";

// Grouped by app, each has `app`, by provider, `provider`, and by model both of these. null: made-up keys, no provider
// tried, or a last try that failed before any model answered.
export type RequestGroup = { requests: number } & (
  | { app: (AppName & { deleted: boolean }) | null }
  | { provider: Provider | null; model?: string | null } // `model` only when grouped by model
);

export interface RequestGroups extends RequestCount {
  price_list: PriceList;
  more: boolean;
  groups: RequestGroup[]; // the most requests first, apps 50 at a time
}

// null: nothing to add up, which isn't the same as 0.
export interface Amounts {
  tokens: number | null;
  real: string | null;
  demo: string | null;
}

// What kind of failure ended a try. Null on a try that didn't fail, and on older ones.
export type FailureKind = "hiccup" | "too_fast" | "out_of_money" | "written_wrong" | "silent" | "key_refused";

export interface RequestPart {
  provider: Provider;
  model: string | null; // null: it failed before any model answered
  failed: boolean;
  failure_kind: FailureKind | null;
  error: string | null;
  running: boolean;
  input: Amounts;
  output: Amounts;
  total: Amounts;
}

// One thing that happened to a request: a check, or a try at a provider.
export interface RequestStep {
  kind: "check" | "try";
  name: "key" | "limits" | "reserve" | "settle" | "try";
  provider: Provider | null; // of a try, and of the reserve and settle for it
  model: string | null;
  started_at: string;
  ms: number | null; // null: still running, or the gateway crashed during it
  passed: boolean | null; // null: still running
  why: string | null; // why it didn't pass, and what was tried next
}

// What the list's row has, with the app's id, and without the list's two token counts.
export interface RequestDetails extends Omit<RequestRow, "app" | "tokens_in" | "tokens_out"> {
  app: (AppName & { deleted: boolean }) | null;
  key_start: string | null;
  key_cancelled: boolean;
  backup_reason: string | null; // like "OpenAI was marked down" or "OpenAI failed"
  messages: { role: string; content: string }[] | null; // null: the prompt can't be read as messages
  prompt: string | null; // the saved text, only when `messages` is null
  reply: string | null;
  parts: RequestPart[];
  steps: RequestStep[]; // empty for a request from before the checks were saved
}

// Requests still running count in `requests` only. The reply times are of the answered ones, null without any.
export interface UsageTotals {
  requests: number;
  done: number;
  refused: number;
  failed: number;
  tokens_in: number;
  tokens_out: number;
  real_cost: string;
  demo_cost: string;
  median_ms: number | null;
  p95_ms: number | null;
}

// When it starts can be before the timeframe does, which cuts off the first step.
export type UsageStep = UsageTotals & { starts_at: string };

// `requests` counts each request that tried this model once.
export type ModelUsage = Pick<
  UsageTotals,
  "requests" | "tokens_in" | "tokens_out" | "real_cost" | "demo_cost" | "median_ms"
> & { provider: Provider; model: string };

export interface UsageReason {
  status: "refused" | "failed" | null; // null: all reasons after the ten most frequent, together
  reason: string | null; // null with a status: no reason was saved
  requests: number;
}

export type AppUsage = UsageTotals & {
  app: (AppName & { deleted: boolean }) | null; // null: all made-up keys together
  last_request: string;
};

// What the Usage page and an app's page both show.
export interface UsageReport {
  price_list: PriceList;
  step: "5-minutes" | "hour" | "day" | "month"; // how long a step of `series` is
  total: UsageTotals;
  before: UsageTotals | null; // the period right before, just as long. null: it had no request
  series: UsageStep[]; // every step of the timeframe, oldest first
  models: ModelUsage[]; // highest cost first
  reasons: UsageReason[]; // most frequent first
}

export interface Usage extends UsageReport {
  apps: AppUsage[]; // highest cost first, made-up keys last
}

// Something that's wrong now. It leaves the list by itself when it's fixed. `key` stays the same while it lasts.
export type Alert = { key: string } & (
  | { kind: "low_budget"; app: AppName; provider: Provider; left: string; alert_amount: string }
  | { kind: "top_ups_stopped"; app: AppName; provider: Provider }
  | { kind: "provider_down" | "provider_failing"; provider: Provider }
  | { kind: "app_limited"; app: AppName; limit: keyof AppLimits }
  | { kind: "waiting"; waiting: number } // people waiting for approval, for admins only
);

export interface AlertList {
  alerts: Alert[]; // 50 at most
  more: number; // how many there are besides these
}

// One app's budget at one provider, in this budget month.
export interface BudgetBarOfApp extends Budget {
  app: AppName;
  spent: string;
  reserved: string;
  left: string; // with what's reserved
  runs_out_on: string | null; // at this month's rate. null: nothing to say
  next_top_up_on: string | null;
}

export interface BudgetBars {
  budgets: BudgetBarOfApp[]; // those that run out first are first
  more: boolean;
}

type GatewayErrorType =
  | "bad_request"
  | "wrong_details"
  | "too_many_tries"
  | "not_logged_in"
  | "logged_out"
  | "waiting"
  | "blocked"
  | "not_allowed"
  | "already_taken"
  | "not_found"
  | "out_of_date"
  | "last_admin"
  | "key_unreadable"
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

let changed: (() => void) | undefined;
// Addresses that are sent to and change nothing an alert is about: what only reads, and logging out.
const NO_CHANGE = /\/(search|check-name|check-email|logout)\b/;

// Runs after each change the gateway has taken from this tab, so that the alerts can be asked for at once.
export function onChangeMade(run: typeof changed) {
  changed = run;
}

interface Asking {
  asFile?: boolean; // a good answer is a file to save, and comes as a GatewayFile
  byItself?: boolean; // the page only looks, without the person, so it doesn't count as using the dashboard
  signal?: AbortSignal;
}

async function callGateway<Answer>(
  method: "GET" | "POST" | "PUT",
  path: string,
  body?: object,
  { asFile, byItself, signal }: Asking = {}
): Promise<Answer> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: byItself ? { "Asked-By-Itself": "1" } : body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
      signal,
    });
  } catch {
    throw unreachable(0);
  }
  if (res.ok && method !== "GET" && !NO_CHANGE.test(path)) {
    changed?.();
  }
  if (res.status === 204) {
    return undefined as Answer;
  }
  if (res.ok && asFile) {
    const name = res.headers.get("Content-Disposition")?.match(/filename="(.+)"/)?.[1] ?? "";
    // The connection can drop before the whole file is there.
    const content = await res.blob().catch(() => {
      throw unreachable(0);
    });
    return { name, content } as Answer;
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

// What signing up would say about one of its boxes, while it's typed. Needs no login.
export function checkSignUp(box: { username: string } | { email: string }) {
  return callGateway<Checked>("POST", "/api/sign-up/check", box);
}

export function logIn(username: string, password: string) {
  return callGateway<Person>("POST", "/api/login", { username, password });
}

// Always answered the same way, so it doesn't tell whether the email has an account.
export function forgotPassword(email: string) {
  return callGateway<void>("POST", "/api/forgot-password", { email });
}

// `token` is the secret part of the link in the email. `wait_minutes`: how long nobody can log in from here,
// after too many wrong passwords. 0: they can.
export function setNewPassword(token: string, password: string) {
  return callGateway<{ wait_minutes: number }>("POST", "/api/new-password", { token, password });
}

export function logOut() {
  return callGateway<void>("POST", "/api/logout");
}

export function whoAmI() {
  return callGateway<Me>("GET", "/api/me");
}

export function getPeople(search = "") {
  return callGateway<PeopleAnswer>("GET", search ? `/api/people?${new URLSearchParams({ search })}` : "/api/people");
}

// `after` is the last row's username, for "Load more".
export function getMorePeople<Name extends keyof PeopleLists>(list: Name, after: string, search: string) {
  const query = new URLSearchParams({ list, after, ...(search && { search }) });
  return callGateway<PeopleLists[Name]>("GET", `/api/people/more?${query}`);
}

// For the menu, which asks again and again: the gateway doesn't count it as using the dashboard.
export function getWaitingCount() {
  return callGateway<{ waiting: number }>("GET", "/api/people/waiting");
}

// Asked again and again too, and not counted either.
export function getAlerts() {
  return callGateway<AlertList>("GET", "/api/alerts");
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

export function getAudit({ who, kind, search, timeframe, from, to, before }: AuditFilters = {}) {
  const query = new URLSearchParams();
  if (who !== undefined) query.set("who", who);
  if (kind) query.set("kind", kind);
  if (search) query.set("search", search);
  if (timeframe) query.set("timeframe", timeframe);
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  if (before !== undefined) query.set("before", String(before));
  return callGateway<AuditList>("GET", query.size ? `/api/audit?${query}` : "/api/audit");
}

export function getAuditFilters() {
  return callGateway<AuditChoices>("GET", "/api/audit/filters");
}

type AppId = number | string; // a string when it comes from the page's address

const appPath = (appId: AppId) => `/api/apps/${encodeURIComponent(appId)}`;

// Which Live map it is. `also` is the app the search added to it. Without a provider: all of them.
export interface MapView {
  timeframe: Timeframe;
  measure: Measure;
  also?: number;
  provider?: Provider;
  model?: string; // one of the provider's
}

// A provider's pick, as an address says it.
const pickedProvider = (provider?: Provider, model?: string) => ({ ...(provider && { provider }), ...(model && { model }) });

const mapParameters = ({ timeframe, measure, also, provider, model }: MapView) => ({
  measure,
  ...timeframe,
  ...(also && { also: String(also) }),
  ...pickedProvider(provider, model),
});

// The query that keeps the Apps list to the "other apps" of this Live map. The Apps page has it in its own address too.
export function otherAppsQuery(view: MapView) {
  return `${new URLSearchParams({ others: "true", ...mapParameters(view) })}`;
}

// `search` finds apps by their name or a developer's name or email, and `after` is the last row's app id, for
// "Load more". What was searched may be part of a key, so it goes in the body, never in the address. `which` is the
// rest of the address: the order, and the Live map whose other apps they are.
export function getApps(search = "", after?: number, which = "", byItself?: boolean) {
  if (search) return callGateway<AppList>("POST", `/api/apps/search${which && `?${which}`}`, { search, after });
  const query = [which, after !== undefined && `after=${after}`].filter(Boolean).join("&");
  return callGateway<AppList>("GET", query ? `/api/apps?${query}` : "/api/apps", undefined, { byItself });
}

export function getApp(appId: AppId) {
  return callGateway<AppDetails>("GET", appPath(appId));
}

// How many changes to apps have gone through, so that what was loaded before one can be told as out of date.
let appChanges = 0;
export const appChangeCount = () => appChanges;

async function changeApp<Answer>(path: string, body?: object) {
  const answer = await callGateway<Answer>("POST", path, body);
  appChanges += 1;
  return answer;
}

export function createApp(app: NewApp) {
  return callGateway<AppName>("POST", "/api/apps", app);
}

// Asked while someone types: what Save would say, or null. In the body, so that no email ends up in an address.
type Checked = { problem: string | null };

// `appId` is the app being renamed, null for a new one.
export function checkAppName(name: string, appId: number | null) {
  return callGateway<Checked>("POST", "/api/apps/check-name", { name, app_id: appId });
}

export function checkDeveloperEmail(developerId: number, email: string) {
  return callGateway<Checked>("POST", `/api/developers/${developerId}/check-email`, { email });
}

export function renameApp(appId: AppId, name: string) {
  return changeApp<AppName>(`${appPath(appId)}/rename`, { name });
}

export function deleteApp(appId: AppId) {
  return changeApp<void>(`${appPath(appId)}/delete`);
}

export function addDeveloper(appId: AppId, name: string, email: string) {
  return changeApp<{ developers: Developer[] }>(`${appPath(appId)}/developers`, { name, email });
}

// `keyId` is the app's working key as the admin saw it, null for none: if it changed meanwhile, nobody is removed.
export function removeDeveloper(appId: AppId, developerId: number, keyId: number | null) {
  return changeApp<{ developers: Developer[]; new_key_made: boolean }>(
    `${appPath(appId)}/developers/${developerId}/remove`,
    { key_id: keyId }
  );
}

export function changeDeveloperEmail(developerId: number, email: string) {
  return changeApp<Developer>(`/api/developers/${developerId}/email`, { email });
}

export function createKey(appId: AppId) {
  return changeApp<{ key: string }>(`${appPath(appId)}/key/create`);
}

// Also for Copy: each call is saved as a look.
export function showKey(appId: AppId) {
  return callGateway<{ key: string }>("POST", `${appPath(appId)}/key/show`);
}

// `keyId` is the key the page shows. If a new one has replaced it, the gateway refuses.
export function cancelKey(appId: AppId, keyId: number) {
  return changeApp<void>(`${appPath(appId)}/key/cancel`, { key_id: keyId });
}

// In the body, so that no part of a key ends up in an address.
export function searchKeys(part: string) {
  return callGateway<KeyMatches>("POST", "/api/keys/search", { part });
}

// One provider's change: a field that's left out keeps its saved value. An alert level of null is no alert.
export type BudgetChange = Partial<Budget> & Pick<Budget, "provider">;

export function setBudgets(appId: AppId, budgets: BudgetChange[]) {
  return changeApp<{ budgets: Budget[] }>(`${appPath(appId)}/budgets`, { budgets });
}

export function getModels() {
  return callGateway<{ models: GatewayModel[]; default: string }>("GET", "/api/models");
}

export function setDefaultModel(appId: AppId, model: string) {
  return changeApp<{ default_model: string }>(`${appPath(appId)}/default-model`, { model });
}

// Only the limits that changed: one that's left out keeps its saved value.
export function setLimits(appId: AppId, limits: Partial<AppLimits>) {
  return changeApp<AppLimits>(`${appPath(appId)}/limits`, limits);
}

export function getProviders() {
  return callGateway<{ providers: ProviderState[] }>("GET", "/api/providers");
}

export function markProviderDown(name: Provider) {
  return callGateway<ProviderState>("POST", `/api/providers/${name}/down`);
}

export function markProviderUp(name: Provider) {
  return callGateway<ProviderState>("POST", `/api/providers/${name}/up`);
}

export function setFakeMode(mode: FakeMode) {
  return callGateway<{ mode: FakeMode }>("PUT", "/api/providers/northwind/mode", { mode });
}

export function getLiveMap(view: MapView, byItself?: boolean) {
  const query = new URLSearchParams(mapParameters(view));
  return callGateway<LiveMap>("GET", `/api/live-map?${query}`, undefined, { byItself });
}

// Asked again and again by every open map, and never counted as using the dashboard. `since` is the answer before:
// without it no request is new.
export function getMapNews(since: MapNews | undefined, provider: Provider | undefined, signal: AbortSignal, model?: string) {
  const query = new URLSearchParams({ ...(since && { after: String(since.last) }), ...pickedProvider(provider, model) });
  since?.awaited.forEach((id) => query.append("awaited", String(id)));
  return callGateway<MapNews>("GET", `/api/live-map/news${query.size ? `?${query}` : ""}`, undefined, { signal });
}

// The apps closest to their requests a minute, with what each sent in the last one, whatever the map shows. Asked
// again and again, and not counted as using the dashboard.
export interface Headroom {
  apps: (AppName & { requests: number; limit: number })[];
}

export function getHeadroom() {
  return callGateway<Headroom>("GET", "/api/live-map/headroom");
}

// What keeps the Requests page to some requests: the words in its search box, and its status pick (none is all).
const narrowedTo = (search: string, status?: RequestStatus) => ({ ...(search && { search }), ...(status && { status }) });

// `before` is the last row's request ID, for "Load more". `group` keeps the list to one group of the grouped page.
export function getRequests(search: string, before?: string, group?: RequestFilter, status?: RequestStatus) {
  const query = new URLSearchParams({ ...group, ...narrowedTo(search, status), ...(before !== undefined && { before }) });
  return callGateway<RequestList>("GET", query.size ? `/api/requests?${query}` : "/api/requests");
}

// `show` is how many apps, when more than the first 50: "Load more" asks for them all again.
export function getRequestGroups(by: Grouping, search: string, show?: number, status?: RequestStatus) {
  const more = show && show > 50 && { show: String(show) };
  const query = new URLSearchParams({ by, ...narrowedTo(search, status), ...more });
  return callGateway<RequestGroups>("GET", `/api/requests/groups?${query}`);
}

export function getRequest(requestId: string) {
  return callGateway<RequestDetails>("GET", `/api/requests/${encodeURIComponent(requestId)}`);
}

// The key it was sent with, also if that was cancelled since. Each call is saved as a look.
export function showRequestKey(requestId: string) {
  return callGateway<{ key: string }>("POST", `/api/requests/${encodeURIComponent(requestId)}/key/show`);
}

// Without a provider: all of them.
const usageQuery = (timeframe: Timeframe, provider?: Provider, model?: string) =>
  new URLSearchParams({ ...timeframe, ...pickedProvider(provider, model) });

export function getUsage(timeframe: Timeframe, provider?: Provider, model?: string) {
  return callGateway<Usage>("GET", `/api/usage?${usageQuery(timeframe, provider, model)}`);
}

export interface GatewayFile {
  name: string;
  content: Blob;
}

/** "By app" as a CSV file, all of its rows. */
export function getUsageCsv(timeframe: Timeframe, provider?: Provider, model?: string) {
  return callGateway<GatewayFile>("GET", `/api/usage.csv?${usageQuery(timeframe, provider, model)}`, undefined, { asFile: true });
}

export function getBudgetBars(show: number) {
  return callGateway<BudgetBars>("GET", `/api/usage/budgets?show=${show}`);
}

export function getAppUsage(appId: AppId, timeframe: Timeframe, provider?: Provider, model?: string) {
  return callGateway<UsageReport>("GET", `${appPath(appId)}/usage?${usageQuery(timeframe, provider, model)}`);
}
