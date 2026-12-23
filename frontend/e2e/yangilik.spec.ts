import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { api, dialog, kirdi, panel, PAROL, saqla } from "./yordam";

/** Til, mavzu, kunbay kalendar va arxivdan yuklash. O'z demo tashkilotida: til almashishi boshqa testlarga ta'sir qilmaydi. */
test.describe.configure({ mode: "serial" });
let p: Page;
const xato: string[] = [];
test.beforeAll(async ({ browser }) => {
  p = await (await browser.newContext({ colorScheme: "dark" })).newPage();
  p.on("pageerror", (e) => xato.push(e.message));
  p.on("response", (r) => { if (r.status() >= 400 && r.status() !== 401 && r.url().includes("/api/")) xato.push(`${r.status()} ${r.url()}`); });
});
test.afterAll(async () => { await p.close(); });
const til = (q: Page, l: string) => q.locator(`button[lang=${l}]:visible`).first().click();

test("Til: kirish sahifasida, yuqori panelda va hisobda bir xil saqlanadi", async ({ browser }) => {
  await p.goto("/");
  await expect(p.getByRole("heading", { name: "Tizimga kirish" })).toBeVisible();        // standart til o'zbekcha
  await til(p, "ru");
  await expect(p.getByRole("heading", { name: "Войти" })).toBeVisible();
  await p.getByLabel("Email").fill("til@aqillik.uz");
  await p.getByLabel("Пароль", { exact: true }).fill("Xato-parol-000");
  await p.getByRole("button", { name: "Войти" }).click();
  await expect(p.getByText("Неверный email или пароль.")).toBeVisible();                 // server xatosi ham shu tilda
  await p.getByLabel("Пароль", { exact: true }).fill(PAROL);
  await p.getByRole("button", { name: "Войти" }).click();
  await expect(p.locator("#main h1")).toHaveText("Обзор");
  await expect(panel(p, "Последние события").getByRole("listitem").first()).toContainText(/[а-яё]{4}/i);
  expect((await api(p, "GET", "/auth/me")).body.user).toMatchObject({ language: "ru", language_chosen: true });
  // Boshqa brauzer: hisobdagi til o'zi qo'llanadi
  const c = await browser.newContext(), q = await c.newPage();
  await kirdi(q, "til@aqillik.uz");
  await expect(q.locator("#main h1")).toHaveText("Обзор");
  await til(q, "en");
  await expect(q.locator("#main h1")).toHaveText("Overview");
  await expect(q.locator("html")).toHaveAttribute("lang", "en");
  await c.close();
});

test("Hisobot va fayl tanlangan tilda", async () => {
  await p.reload();
  await expect(p.locator("#main h1")).toHaveText("Overview");                             // boshqa brauzerdagi tanlov yetib keldi
  await panel(p, "AI report").getByRole("link", { name: "View full report" }).click();
  await expect(p.getByRole("heading", { name: /^Daily report:/ })).toBeVisible();
  await expect(panel(p, "1. Summary")).toContainText("During the day");
  const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: "PDF", exact: true }).click()]);
  expect(readFileSync(await d.path()).subarray(0, 5).toString()).toBe("%PDF-");
  await p.goto("/sozlamalar");
  await p.getByRole("button", { name: "O‘zbekcha" }).last().click();
  await expect(p.locator("#main h1")).toHaveText("Sozlamalar");
});

test("Mavzu: tizimnikidan boshlanadi, tanlov saqlanadi", async () => {
  const fon = () => p.evaluate(() => getComputedStyle(document.documentElement).backgroundColor), html = p.locator("html");
  await expect(html).toHaveAttribute("data-theme", "dark");                               // brauzer qorong'i rejimda
  const tun = await fon();
  await p.getByRole("button", { name: "Yorug‘ ko‘rinishga o‘tish" }).first().click();
  await expect(html).toHaveAttribute("data-theme", "light");
  expect(await fon()).not.toBe(tun);
  await p.reload();
  await expect(html).toHaveAttribute("data-theme", "light");
  await p.getByRole("button", { name: "Tizimdagidek" }).click();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await p.emulateMedia({ colorScheme: "light" });
  await expect(html).toHaveAttribute("data-theme", "light");                              // tizim almashsa, sahifa ham ergashadi
});

test("Kunbay oylik: ro'yxat, kalendar va yangi stavka", async () => {
  await p.goto("/xodimlar");
  const q = p.getByRole("row", { name: /Alisher Karimov/ });
  await expect(q).toContainText(/\d+(,5)? \/ 2\d kun/);
  await expect(q).toContainText("oyligi 5 600 000 so‘m");
  await expect(p.getByRole("columnheader", { name: /Soat/ })).toHaveCount(0);
  await q.getByRole("link").click();
  const k = panel(p, "Oylik davomat va hisob");
  await k.getByRole("button", { name: "Oldingi oy" }).click();
  await expect(k.locator("button[data-state=full]").first()).toBeVisible();
  await k.locator("button[data-state=full]").first().click();
  await expect(k).toContainText(/To‘liq kun, 0\d:\d\d – \d\d:\d\d/);
  await expect(k).toContainText(/\(5\s600\s000\sso‘m ÷ 2\d\) × \d+(,5)? kun/);
  await p.getByRole("button", { name: "Yangi stavka" }).click();
  await dialog(p).getByLabel("Ish haqi turi").selectOption({ label: "Kunlik stavka" });
  await dialog(p).getByLabel("Kunlik stavka, so‘m").fill("250000");
  await saqla(p, "Stavkani saqlash");
  await expect(panel(p, "Ish haqi stavkasi")).toContainText("250 000 so‘m");
});

test("Arxiv: klip yuklab olinadi, xato bo'lsa sababi ko'rinadi", async () => {
  await p.goto("/arxiv");
  const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: /^Yuklab olish/ }).first().click()]);
  expect(d.suggestedFilename()).toMatch(/^DEMO_[\w-]+_20\d\d-\d\d-\d\d_\d\d-\d\d-\d\d\.(mp4|webm)$/);
  expect(readFileSync(await d.path()).length).toBeGreaterThan(20_000);
  await expect(p.getByText(/DEMO_.* saqlandi/)).toBeVisible();
  expect((await api(p, "GET", "/audit-logs")).body.items[0].action).toBe("evidence.download");
  await p.route("**/archive/events/*/download*", (r) => r.fulfill({ status: 404, json: { error: { code: "not_found", message: "Dalil topilmadi yoki saqlash muddati tugagan.", fields: {} } } }));
  await p.getByRole("button", { name: /^Yuklab olish/ }).first().click();
  await expect(p.getByRole("alert").filter({ hasText: "Dalil topilmadi" })).toBeVisible();
  await p.unroute("**/archive/events/*/download*");
  await expect(p.getByRole("button", { name: /^Yuklab olish/ }).first()).toBeEnabled();
  expect(xato.filter((x) => !x.includes("/archive/events/"))).toEqual([]);
});
