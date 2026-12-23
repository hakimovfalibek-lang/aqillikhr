import { expect, type Locator, type Page } from "@playwright/test";

export const PAROL = "Sinov-parol-123";
/** Muhitni boshqarish: stack.py. Faqat testda bor. */
export async function boshqar<T = unknown>(yol: string, d: unknown = {}): Promise<T> {
  const r = await fetch(`http://127.0.0.1:8791/${yol}`, { method: "POST", body: JSON.stringify(d) }), j = await r.json();
  if (!r.ok) throw new Error(`${yol}: ${j.xato}`);
  return j as T;
}
export interface Xabar { id: number; chat_id: number; matn: string; rasm: number; tugmalar: string | null }

export async function kir(p: Page, email: string, parol = PAROL) {
  await p.goto("/");
  await p.getByLabel("Email").fill(email);
  await p.getByLabel("Parol", { exact: true }).fill(parol);
  await p.getByRole("button", { name: "Kirish" }).click();
}
export async function kirdi(p: Page, email: string, parol = PAROL) { await kir(p, email, parol); await expect(p.locator("#main h1")).toBeVisible(); }
export const panel = (p: Page | Locator, nom: string) => p.locator("section").filter({ has: p.getByRole("heading", { name: nom, exact: true }) });
export const dialog = (p: Page) => p.locator("dialog[open]");
/** Dialog ichidagi formani to'ldiradi: nom → qiymat. Ro'yxat bo'lsa variant matni bilan tanlaydi. */
export async function toldir(p: Page, v: Record<string, string>) {
  for (const [k, x] of Object.entries(v)) {
    const f = dialog(p).locator(`[name="${k}"]`);
    if (await f.evaluate((e) => e.tagName === "SELECT")) await f.selectOption({ label: x }); else await f.fill(x);
  }
}
export const saqla = async (p: Page, tugma = "Saqlash") => { await dialog(p).getByRole("button", { name: tugma, exact: true }).click(); };
/** Ilova sessiyasi va CSRF tokeni bilan API so'rovi (brauzer konsolidan qilingandek). */
export const api = (p: Page, usul: string, yol: string, body?: unknown) => p.evaluate(async ([u, y, b]) => {
  const me = await (await fetch("/api/v1/auth/me")).json();
  const r = await fetch("/api/v1" + y, { method: u as string, headers: { "X-CSRF-Token": me.csrf_token ?? "", ...(b ? { "Content-Type": "application/json" } : {}) }, body: b ? JSON.stringify(b) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, [usul, yol, body ?? null] as const);
/** O'tgan oydagi n-ish kuni (Du–Sha). */
export function otganOy() {
  const t = new Date(Date.now() + 5 * 3600e3), y = t.getUTCFullYear(), m = t.getUTCMonth(), f = (d: Date) => d.toISOString().slice(0, 10), kun: string[] = [];
  for (let d = new Date(Date.UTC(y, m - 1, 1)); d.getUTCMonth() !== m; d = new Date(+d + 864e5)) if (d.getUTCDay()) kun.push(f(d));
  return { bosh: f(new Date(Date.UTC(y, m - 1, 1))), oxir: f(new Date(Date.UTC(y, m, 0))), kun };
}
