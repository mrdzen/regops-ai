// The typed API client (openapi-fetch over the generated schema). The app calls the API by relative path on its own
// origin: the Vite dev server proxies it in development, the web server in production (SPEC-006 Q7).
import createClient from "openapi-fetch";
import type { paths } from "./schema";
import type { ApiErrorBody } from "./types";

export const api = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? "",
  // Looked up at call time, not at import: test tools (MSW) replace the global fetch after modules load.
  fetch: (request) => globalThis.fetch(request),
});

/** An answer from the API that is not a success: its status and the API's own code and message. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function isErrorBody(body: unknown): body is ApiErrorBody {
  return typeof body === "object" && body !== null && "error" in body;
}

/** The data of a successful answer, or an ApiError carrying the API's message. A network failure (no answer at all)
 * is left as the fetch error it is, so callers can tell the two apart. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  const { data, error, response } = result;
  if (response.ok && data !== undefined) return data;
  if (isErrorBody(error)) throw new ApiError(response.status, error.error.code, error.error.message);
  throw new ApiError(response.status, "error", `the API answered ${response.status}`);
}

export function isApiError(e: unknown, status?: number): e is ApiError {
  return e instanceof ApiError && (status === undefined || e.status === status);
}
