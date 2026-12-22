export class ApiError extends Error {
  readonly status: number;
  readonly endpoint: string;
  readonly detail: string;

  constructor(endpoint: string, status: number, detail: string) {
    super(`${endpoint} failed (${status}): ${detail}`);
    this.name = "ApiError";
    this.endpoint = endpoint;
    this.status = status;
    this.detail = detail;
  }
}

const DEFAULT_TIMEOUT_MS = 8000;

function getApiBaseUrl(): string {
  const envBase = import.meta.env?.VITE_API_BASE_URL;
  if (typeof envBase === "string" && envBase.trim().length > 0) {
    return envBase.replace(/\/+$/, "");
  }
  return "";
}

export interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  timeoutMs?: number;
  retries?: number;
  signal?: AbortSignal;
}

async function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const method = options.method ?? "GET";
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const maxRetries = options.retries ?? (method === "GET" ? 1 : 0);
  const url = `${getApiBaseUrl()}${path}`;

  let lastErr: unknown;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    const onExternalAbort = () => controller.abort();
    if (options.signal) {
      if (options.signal.aborted) controller.abort();
      options.signal.addEventListener("abort", onExternalAbort, { once: true });
    }

    try {
      const headers: Record<string, string> = {};
      let bodyStr: string | undefined;
      if (options.body !== undefined) {
        headers["Content-Type"] = "application/json";
        bodyStr = JSON.stringify(options.body);
      }

      const res = await fetch(url, {
        method,
        headers,
        body: bodyStr,
        signal: controller.signal,
      });

      const contentType = res.headers.get("content-type") ?? "";
      const isJson = contentType.includes("application/json");
      const parsed = isJson ? await res.json().catch(() => null) : null;

      if (!res.ok) {
        const detail =
          (parsed && typeof parsed === "object" && "detail" in parsed && String(parsed.detail)) ||
          res.statusText ||
          `HTTP ${res.status}`;
        const err = new ApiError(path, res.status, detail);
        // Do not retry 4xx client errors
        if (res.status >= 400 && res.status < 500) {
          throw err;
        }
        throw err;
      }

      if (!isJson) {
        throw new ApiError(path, res.status, "Expected JSON response from backend.");
      }

      return parsed as T;
    } catch (err) {
      lastErr = err;
      if (options.signal?.aborted) {
        throw err;
      }
      if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
        throw err;
      }
      if (attempt < maxRetries) {
        await sleep(250 * (attempt + 1));
      }
    } finally {
      window.clearTimeout(timer);
      options.signal?.removeEventListener("abort", onExternalAbort);
    }
  }

  if (lastErr instanceof ApiError) {
    throw lastErr;
  }
  const msg =
    lastErr instanceof Error
      ? lastErr.name === "AbortError"
        ? `Request timed out after ${timeoutMs} ms`
        : lastErr.message
      : String(lastErr);
  throw new ApiError(path, 0, msg);
}
