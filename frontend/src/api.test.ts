import { afterEach, describe, expect, it, vi } from "vitest";
import {
  approvePerson,
  bringBackPerson,
  changeRole,
  getAudit,
  getAuditFilters,
  getPeople,
  getPerson,
  logIn,
  logOut,
  rejectPerson,
  removePerson,
  setPassword,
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

describe("Addresses of the People and Audit pages", () => {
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
      () => getAudit({ who: "raj", kind: "Person", from: "2026-12-14", to: "2026-12-23", before: 51 }),
      "/api/audit?who=raj&kind=Person&from=2026-12-14&to=2026-12-23&before=51",
    ],
    ["the filters' choices", () => getAuditFilters(), "/api/audit/filters"],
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
