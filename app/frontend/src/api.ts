export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public detail: Record<string, unknown> = {}) { super(message); }
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method, credentials: "same-origin",
    headers: { ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...(method !== "GET" ? { "X-ClipOps": "1" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  const data = text ? JSON.parse(text) : {};
  if (!r.ok) {
    const e = data.error ?? { code: "http_" + r.status, message: r.statusText };
    throw new ApiError(r.status, e.code, e.message, e.detail ?? {});
  }
  return data as T;
}
export const get = <T,>(u: string) => call<T>("GET", u);
export const post = <T,>(u: string, b?: unknown) => call<T>("POST", u, b ?? {});
export const put = <T,>(u: string, b?: unknown) => call<T>("PUT", u, b ?? {});

export const del = <T,>(u: string) => call<T>("DELETE", u);
