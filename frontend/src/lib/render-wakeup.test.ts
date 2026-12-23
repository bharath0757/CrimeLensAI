import { afterEach, expect, test, vi } from "vitest";
import { fetchRenderApi } from "./render-wakeup";

const origin = "https://crimelens-api-xdye.onrender.com";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("retries login through an HTML wake-up response and a temporary failure", async () => {
  vi.useFakeTimers();
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response("Starting", { headers: { "Content-Type": "text/html" } }))
    .mockRejectedValueOnce(new TypeError("Network error"))
    .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "test" })));
  vi.stubGlobal("fetch", fetchMock);
  const login = fetchRenderApi(origin, "/api/v1/auth/login", { method: "POST" });
  await vi.advanceTimersByTimeAsync(7_000);
  expect(await (await login).json()).toEqual({ access_token: "test" });
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

test("warms the backend before a write and leaves a failed write for user review", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.now() + 15 * 60_000);
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ status: "healthy" })))
    .mockResolvedValueOnce(new Response(null, { status: 504 }));
  vi.stubGlobal("fetch", fetchMock);
  const response = await fetchRenderApi(origin, "/api/v1/cases", { method: "POST", body: "{}" });
  expect(response.status).toBe(504);
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([origin + "/health", origin + "/api/v1/cases"]);
});
