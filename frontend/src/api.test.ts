import { afterEach, describe, expect, it, vi } from "vitest";
import { logIn, logOut, whoAmI } from "./api";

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
