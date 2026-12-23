// Every call from the dashboard to the gateway. The login is an HttpOnly cookie, which the browser
// sends by itself, so the page never handles a token.

export interface Person {
  username: string;
  role: "admin" | "viewer";
  status: "waiting" | "approved" | "rejected" | "removed";
}

export type Me = Person & { company_name: string };

export type GatewayErrorType =
  | "bad_request"
  | "wrong_details"
  | "not_logged_in"
  | "logged_out"
  | "waiting"
  | "blocked"
  | "not_allowed"
  | "already_taken"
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
    throw new GatewayError(error.type, error.message, res.status);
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
