// Requests to the local server.

const KEY = "debloat-token";

/** The server has stopped, or this page no longer belongs to it. */
export class ClosedError extends Error {}

/** The server refused the request. The message is ready to show. */
export class RequestError extends Error {}

export async function post(route, body = {}) {
  let response;
  let reply;
  try {
    response = await fetch(route, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Debloat-Token": sessionStorage.getItem(KEY) || "" },
      body: JSON.stringify(body),
    });
    reply = await response.json();
  } catch {
    throw new ClosedError();
  }
  if (response.status === 403) throw new ClosedError();
  if (!response.ok) throw new RequestError(reply.error || "Something went wrong.");
  return reply;
}

/** Swap the one-time token in the address for a session token. */
export async function signIn() {
  const launch = location.hash.slice(1);
  if (!launch) return;
  history.replaceState(null, "", location.pathname);
  const { token } = await post("/api/session", { token: launch });
  sessionStorage.setItem(KEY, token);
}
