import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../api/AuthContext";

/** Simule fetch : routes = { "POST /auth/login": {status, body} | fonction }. */
export function mockFetch(routes) {
  const calls = [];
  global.fetch = vi.fn(async (url, opts = {}) => {
    const method = opts.method || "GET";
    const path = url.replace("/api/v1", "");
    calls.push({ method, path, body: opts.body, headers: opts.headers || {} });
    const key = Object.keys(routes).find((k) => {
      const [m, p] = k.split(" ");
      return m === method && path.startsWith(p);
    });
    let r = key ? routes[key] : { status: 404, body: { code: "not_found" } };
    if (typeof r === "function") r = r(path, opts);
    const status = r.status || 200;
    return {
      ok: status < 400,
      status,
      json: async () => r.body,
      clone() {
        return this;
      },
      blob: async () => new Blob([JSON.stringify(r.body)]),
    };
  });
  return calls;
}

export function renderApp(ui, { route = "/" } = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider>{ui}</AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
