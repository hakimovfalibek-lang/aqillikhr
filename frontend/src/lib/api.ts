import { lang, tx } from "./i18n";
/** Yagona API mijozi. Manzil, sarlavhalar, vaqt chegarasi, xato va qayta urinish faqat shu yerda. */
export const API = "/api/v1";
const TIMEOUT = 20_000, LONG = 120_000;   // fayl yuklash va hisobotlar uzoqroq kutiladi
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
let csrf = "";
export const setCsrf = (t: string) => { csrf = t; };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields: Record<string, string> = {}) { super(message); }
}

export const EVENT_401 = "aq:401";

/** Faqat o'qish so'rovi qayta yuboriladi. Yozish so'rovi hech qachon: javob kelmagan bo'lsa ham server uni bajargan bo'lishi mumkin. */
const again = (e: unknown) => e instanceof ApiError && [0, 502, 503, 504].includes(e.status);

async function raw(method: string, path: string, body?: unknown, ms = body instanceof FormData ? LONG : TIMEOUT): Promise<Response> {
  for (let n = 0; ; n++) {
    try { return await once(method, path, body, ms); }
    catch (e) { if (method !== "GET" || n >= 2 || !again(e)) throw e; await wait(400 * 3 ** n); }
  }
}

async function once(method: string, path: string, body: unknown, ms: number): Promise<Response> {
  const headers: Record<string, string> = {}, stop = new AbortController(), timer = setTimeout(() => stop.abort(), ms);
  let payload: BodyInit | undefined, r: Response;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  headers["Accept-Language"] = lang;
  if (method !== "GET") headers["X-CSRF-Token"] = csrf;
  try {
    r = await fetch(API + path, { method, headers, body: payload, credentials: "same-origin", signal: stop.signal });
  } catch {
    if (stop.signal.aborted) throw new ApiError(0, "timeout", method === "GET" ? tx("api.server_javob_bermayapti_birozdan_keyin") : tx("api.javob_kelmadi_amal_bajarilgan_bolishi"));
    throw new ApiError(0, "network", tx("api.server_bilan_aloqa_yoq_internet"));
  } finally { clearTimeout(timer); }
  if (!r.ok) {
    const e = (await r.json().catch(() => null))?.error;
    if (r.status === 401 && path !== "/auth/login") window.dispatchEvent(new Event(EVENT_401));
    throw new ApiError(r.status, e?.code ?? "http", e?.message ?? tx("api.server_xatosi", { 0: r.status }), e?.fields ?? {});
  }
  return r;
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await raw(method, path, body);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(p: string) => call<T>("GET", p),
  post: <T = unknown>(p: string, b?: unknown) => call<T>("POST", p, b ?? {}),
  put: <T = unknown>(p: string, b: unknown) => call<T>("PUT", p, b),
  patch: <T = unknown>(p: string, b: unknown) => call<T>("PATCH", p, b),
  del: <T = void>(p: string) => call<T>("DELETE", p),
  /** onPart: 1–100 foiz (server hajmni aytsa). Fayl nomini qaytaradi. */
  async download(p: string, onPart?: (pc: number) => void): Promise<string> {
    const r = await raw("GET", p, undefined, LONG);
    const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "fayl";
    const all = Number(r.headers.get("Content-Length") ?? 0), parts: BlobPart[] = [], rd = r.body!.getReader();
    try {
      for (let got = 0, x = await rd.read(); !x.done; x = await rd.read()) { parts.push(x.value); got += x.value.length; if (all) onPart?.(Math.min(100, Math.round((got / all) * 100))); }
    } catch { throw new ApiError(0, "network", tx("download.broken")); }
    const url = URL.createObjectURL(new Blob(parts, { type: r.headers.get("Content-Type") ?? undefined }));
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    return name;
  },
};

export function qs(o: Record<string, string | number | boolean | string[] | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) {
    if (Array.isArray(v)) v.forEach((x) => p.append(k, x));
    else if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  }
  const s = p.toString();
  return s ? "?" + s : "";
}
