export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

type Issue = { loc: (string | number)[]; msg: string };

function describe(status: number, detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return (detail as Issue[])
      .map((i) => `${String(i.loc.at(-1)).replaceAll("_", " ")}: ${i.msg.replace(/^(Value error, |value )/, "")}`)
      .join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
  if (status >= 500) return "The server could not complete this. Try again in a moment.";
  return `Request failed (${status})`;
}

export async function request(method: string, path: string, body?: unknown): Promise<Response> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: {
        "X-Requested-With": "portal",
        ...(body !== undefined && !form ? { "Content-Type": "application/json" } : {}),
      },
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "The server cannot be reached. Check your connection and try again.");
  }
  if (!response.ok) {
    const detail = await response.json().then((d) => d.detail, () => undefined);
    if (response.status === 401 && path !== "/auth/login" && path !== "/auth/me") {
      window.dispatchEvent(new Event("portal:signed-out"));
    }
    throw new ApiError(response.status, describe(response.status, detail), detail);
  }
  return response;
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await request(method, path, body);
  return response.status === 204 ? (undefined as T) : response.json();
}

export const api = {
  get: <T>(path: string) => json<T>("GET", path),
  post: <T>(path: string, body?: unknown) => json<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => json<T>("PUT", path, body),
  patch: <T>(path: string, body?: unknown) => json<T>("PATCH", path, body ?? {}),
  delete: (path: string) => json<void>("DELETE", path),
};
