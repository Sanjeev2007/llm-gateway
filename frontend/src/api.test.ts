import { afterEach, describe, expect, it, vi } from "vitest";
import {
  addDeveloper,
  approvePerson,
  bringBackPerson,
  cancelKey,
  changeDeveloperEmail,
  changeRole,
  createApp,
  createKey,
  deleteApp,
  getApp,
  getApps,
  getAppUsage,
  getAudit,
  getAuditFilters,
  getPeople,
  getPerson,
  getProviders,
  getRequest,
  getRequests,
  getUsage,
  logIn,
  logOut,
  markProviderDown,
  markProviderUp,
  rejectPerson,
  removeDeveloper,
  removePerson,
  renameApp,
  searchKeys,
  setBudgets,
  setFakeMode,
  setPassword,
  showKey,
  showRequestKey,
  unblockPerson,
  whoAmI,
} from "./api";

function answerWith(response: Response) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(response);
}

describe("Calls to the gateway", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends the details as JSON and gives back the person", async () => {
    const person = { username: "raj", role: "admin", status: "approved" };
    const fetchSpy = answerWith(Response.json(person));

    expect(await logIn("raj", "a-test-password")).toEqual(person);
    expect(fetchSpy).toHaveBeenCalledWith("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: "raj", password: "a-test-password" }),
    });
  });

  it("turns an error answer into a GatewayError", async () => {
    const error = { type: "waiting", message: "Your account is still waiting for approval" };
    answerWith(Response.json({ error }, { status: 403 }));

    await expect(logIn("raj", "a-test-password")).rejects.toMatchObject({ ...error, status: 403 });
  });

  it("says unreachable when no answer comes", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(whoAmI()).rejects.toMatchObject({ type: "unreachable", status: 0 });
  });

  it.each([200, 502])("says unreachable when a %i answer isn't the gateway's JSON", async (status) => {
    answerWith(new Response("<html>not the gateway</html>", { status }));

    await expect(whoAmI()).rejects.toMatchObject({ type: "unreachable", status });
  });

  it("accepts an answer with no body", async () => {
    answerWith(new Response(null, { status: 204 }));

    await expect(logOut()).resolves.toBeUndefined();
  });
});

describe("Addresses of the People, Audit and Usage pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each([
    ["the lists", () => getPeople(), "/api/people"],
    ["a person", () => getPerson("a/b?c&d .."), "/api/people/person?username=a%2Fb%3Fc%26d+.."],
    ["the audit", () => getAudit(), "/api/audit"],
    ["the gateway's records", () => getAudit({ who: "" }), "/api/audit?who="],
    ["filters not chosen", () => getAudit({ kind: "", from: "", to: "" }), "/api/audit"],
    [
      "every filter",
      () => getAudit({ who: "raj", kind: "Person", timeframe: "custom", from: "2026-12-14", to: "2026-12-23", before: 51 }),
      "/api/audit?who=raj&kind=Person&timeframe=custom&from=2026-12-14&to=2026-12-23&before=51",
    ],
    ["the filters' choices", () => getAuditFilters(), "/api/audit/filters"],
    ["the usage", () => getUsage({ timeframe: "month" }), "/api/usage?timeframe=month"],
    [
      "an app's usage",
      () => getAppUsage(7, { timeframe: "custom", from: "2026-12-14", to: "2026-12-23" }),
      "/api/apps/7/usage?timeframe=custom&from=2026-12-14&to=2026-12-23",
    ],
  ])("reads %s", async (_, call, address) => {
    const fetchSpy = answerWith(Response.json({}));

    await call();

    expect(fetchSpy).toHaveBeenCalledWith(address, { method: "GET", headers: undefined, body: undefined });
  });

  it.each([
    ["approve", () => approvePerson("raj"), {}],
    ["reject", () => rejectPerson("raj"), {}],
    ["unblock", () => unblockPerson("raj"), {}],
    ["role", () => changeRole("raj", "admin"), { role: "admin" }],
    ["password", () => setPassword("raj", "a-test-password"), { password: "a-test-password" }],
    ["remove", () => removePerson("raj"), {}],
    ["bring-back", () => bringBackPerson("raj"), {}],
  ])("sends %s with the username in the body", async (action, call, rest) => {
    const fetchSpy = answerWith(new Response(null, { status: 204 }));

    await call();

    expect(fetchSpy).toHaveBeenCalledWith(`/api/people/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: "raj", ...rest }),
    });
  });
});

const APP = {
  name: "Survey chat",
  developers: [{ name: "Ravi", email: "ravi@example.com" }],
  budgets: [{ provider: "openai" as const, monthly_amount: "50.00", alert_amount: null }],
  requests_per_minute: 60,
  tokens_per_minute: 60000,
  max_running: 5,
};

describe("The calls for apps, providers and requests", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each<[string, string, () => Promise<unknown>, object?]>([
    ["GET", "/api/apps", () => getApps()],
    ["GET", "/api/apps?after=7", () => getApps("", 7)],
    ["GET", "/api/apps?sort=spent&order=desc&after=7", () => getApps("", 7, "sort=spent&order=desc")],
    ["POST", "/api/apps/search?sort=spent&order=desc", () => getApps("8f3", 7, "sort=spent&order=desc"), { search: "8f3", after: 7 }],
    ["POST", "/api/apps/search", () => getApps("8f3"), { search: "8f3" }],
    ["POST", "/api/apps/search", () => getApps("8f3", 7), { search: "8f3", after: 7 }],
    ["GET", "/api/apps/3", () => getApp(3)],
    ["POST", "/api/apps", () => createApp(APP), APP],
    ["POST", "/api/apps/3/rename", () => renameApp(3, "Poll chat"), { name: "Poll chat" }],
    ["POST", "/api/apps/3/delete", () => deleteApp(3)],
    ["POST", "/api/apps/3/developers", () => addDeveloper(3, "Ravi", "r@x.in"), { name: "Ravi", email: "r@x.in" }],
    ["POST", "/api/apps/3/developers/7/remove", () => removeDeveloper(3, 7, 8), { key_id: 8 }],
    ["POST", "/api/developers/7/email", () => changeDeveloperEmail(7, "r@x.in"), { email: "r@x.in" }],
    ["POST", "/api/apps/3/key/create", () => createKey(3)],
    ["POST", "/api/apps/3/key/show", () => showKey(3)],
    ["POST", "/api/apps/3/key/cancel", () => cancelKey(3, 8), { key_id: 8 }],
    ["POST", "/api/keys/search", () => searchKeys("8f3"), { part: "8f3" }],
    ["POST", "/api/apps/3/budgets", () => setBudgets(3, APP.budgets), { budgets: APP.budgets }],
    ["GET", "/api/providers", () => getProviders()],
    ["POST", "/api/providers/openai/down", () => markProviderDown("openai")],
    ["POST", "/api/providers/anthropic/up", () => markProviderUp("anthropic")],
    ["PUT", "/api/providers/northwind/mode", () => setFakeMode("slow"), { mode: "slow" }],
    ["GET", "/api/requests", () => getRequests("")],
    ["GET", "/api/requests?before=a_1%26b", () => getRequests("", "a_1&b")],
    ["GET", "/api/requests?search=50%25+%26+off&before=a", () => getRequests("50% & off", "a")],
    ["GET", "/api/requests/a%2Fb%3Fc", () => getRequest("a/b?c")],
    ["POST", "/api/requests/a%2Fb/key/show", () => showRequestKey("a/b")],
    ["GET", "/api/apps/3%2Fkey%3F", () => getApp("3/key?")],
  ])("asks %s %s", async (method, path, call, body) => {
    const fetchSpy = answerWith(Response.json({}));

    await call();

    expect(fetchSpy).toHaveBeenCalledWith(path, {
      method,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  });
});
