// Requests to the local server.

const KEY = "debloat-token";

/** The server cannot be reached. */
export class ClosedError extends Error {}

/** The server is running, but does not accept this tab. */
export class DeniedError extends Error {}

/** The server refused the request. The message is ready to show. */
export class RequestError extends Error {}

async function send(route, body) {
  const response = await fetch(route, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Debloat-Token": sessionStorage.getItem(KEY) || "" },
    body: JSON.stringify(body),
  });
  return { response, reply: await response.json() };
}

/** Send a request. Waking from sleep can drop one, so keep trying for `patience` ms. */
export async function post(route, body = {}, patience = 10000) {
  const deadline = Date.now() + patience;
  for (;;) {
    try {
      const { response, reply } = await send(route, body);
      if (response.status === 403) throw new DeniedError();
      if (!response.ok) throw new RequestError(reply.error || "Something went wrong.");
      return reply;
    } catch (error) {
      if (error instanceof DeniedError || error instanceof RequestError) throw error;
      if (Date.now() >= deadline) throw new ClosedError();
      await new Promise((done) => setTimeout(done, 1000));
    }
  }
}

/** Swap the one-time token in the address for a session token. */
export async function signIn() {
  const launch = location.hash.slice(1);
  if (!launch) return;
  history.replaceState(null, "", location.pathname);
  const { token } = await post("/api/session", { token: launch });
  sessionStorage.setItem(KEY, token);
}
