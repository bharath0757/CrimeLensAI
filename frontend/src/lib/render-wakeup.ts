import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
let waiting = 0;
let lastResponse = 0;
const retryDelays = [2_000, 5_000, 10_000, 15_000];

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function notify() {
  for (const listener of listeners) listener();
}

export function useRenderWakeup() {
  return useSyncExternalStore(subscribe, () => waiting > 0, () => false);
}

function pause(ms: number, signal?: AbortSignal | null): Promise<void> {
  return new Promise((resolve, reject) => {
    signal?.throwIfAborted();
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", abort);
      resolve();
    }, ms);
    function abort() {
      window.clearTimeout(timer);
      reject(signal?.reason);
    }
    signal?.addEventListener("abort", abort, { once: true });
  });
}

async function fetchWithRetry(url: string, options: RequestInit): Promise<Response> {
  let showingStatus = false;
  const timer = window.setTimeout(() => {
    showingStatus = true;
    waiting += 1;
    notify();
  }, 2_000);
  try {
    for (let attempt = 0; ; attempt += 1) {
      const timeout = AbortSignal.timeout(attempt === 0 ? 65_000 : 15_000);
      const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
      try {
        const response = await fetch(url, { ...options, signal });
        const html = response.headers.get("Content-Type")?.includes("text/html");
        const starting = [502, 503, 504].includes(response.status) || (response.ok && html);
        if (!starting) {
          lastResponse = Date.now();
          return response;
        }
        if (attempt === retryDelays.length) {
          return response.ok ? new Response(null, { status: 503, statusText: "Service unavailable" }) : response;
        }
        await response.body?.cancel();
      } catch (error) {
        if (options.signal?.aborted || attempt === retryDelays.length) throw error;
      }
      await pause(retryDelays[attempt], options.signal);
    }
  } finally {
    window.clearTimeout(timer);
    if (showingStatus) {
      waiting -= 1;
      notify();
    }
  }
}

export async function fetchRenderApi(origin: string, path: string, options: RequestInit): Promise<Response> {
  const method = options.method ?? "GET";
  if (method === "GET" || method === "HEAD" || path === "/api/v1/auth/login" ||
      path === "/api/v1/extraction/preview" || path === "/api/v1/extraction/preview-file") {
    return fetchWithRetry(origin + path, options);
  }

  // Wake the gateway before mutations if the browser may have outlasted its idle window.
  // Send the actual write at most once, since a lost response can follow a successful write.
  if (Date.now() - lastResponse > 10 * 60_000) {
    const health = await fetchWithRetry(origin + "/health", { signal: options.signal });
    if (!health.ok) return health;
  }
  return fetch(origin + path, options);
}
