import { expect, test } from "@playwright/test";
import { api, dialog, kir, kirdi, saqla, toldir } from "./yordam";

test("Noto'g'ri parol tushunarli xabar beradi", async ({ page: p }) => {
  await kir(p, "ega@rol.uz", "xato-parol-xato");
  await expect(p.getByRole("alert")).toContainText(/noto‘g‘ri/i);
  await expect(p.getByLabel("Email")).toHaveValue("ega@rol.uz");
});

test("Rollar: menyu, sahifa va API bir xil cheklaydi", async ({ browser, page: p }) => {
  await kirdi(p, "ega@rol.uz");
  await p.goto("/sozlamalar?tab=foydalanuvchilar");
  const parol: Record<string, string> = {};
  for (const [email, rol] of [["menejer@rol.uz", "Menejer"], ["hisob@rol.uz", "Hisobchi"], ["kuzat@rol.uz", "Kuzatuvchi"]]) {
    await p.getByRole("button", { name: "Foydalanuvchi qo‘shish" }).click();
    await toldir(p, { full_name: `${rol} Sinov`, email, role: rol });
    await saqla(p, "Qo‘shish");
    parol[email] = await dialog(p).locator("code").innerText();
    await dialog(p).getByRole("button", { name: "Yopish" }).click();
  }
  const ev = (await api(p, "GET", "/users")).body;
  const kerak: [string, string[], string[], [string, string, number][]][] = [
    ["menejer@rol.uz", ["Hodisalar", "Davomat va Face ID", "Integratsiyalar"], ["Ish haqi", "Audit jurnali"], [["GET", "/finance/overview", 403], ["GET", "/payroll/periods", 403], ["GET", "/audit-logs", 403], ["GET", "/users", 403], ["POST", "/integrations/keys", 403]]],
    ["hisob@rol.uz", ["Ish haqi", "Hujjatlar"], ["Hodisalar", "Jonli monitoring", "Kameralar"], [["GET", "/events", 403], ["GET", "/cameras", 403], ["GET", "/payroll/periods", 200]]],
    ["kuzat@rol.uz", ["Hodisalar", "Kameralar"], ["Ish haqi", "Video arxiv", "Integratsiyalar", "Audit jurnali"], [["GET", "/events", 200], ["GET", "/payroll/periods", 403], ["POST", "/warehouses", 403]]],
  ];
  await Promise.all(kerak.map(async ([email, bor, yoq, soro]) => {
    const c = await browser.newContext(), q = await c.newPage();
    await kir(q, email, parol[email]);
    // Vaqtinchalik parol bilan ishlab bo'lmaydi
    await q.getByLabel("Joriy parol").fill(parol[email]);
    await q.getByLabel("Yangi parol").fill("Yangi-parol-2026");
    await q.getByRole("button", { name: "Parolni saqlash" }).click();
    const menyu = q.getByRole("navigation", { name: "Asosiy menyu" });
    await expect(menyu).toBeVisible();
    await menyu.getByRole("button", { name: "Sozlamalar" }).click();   // yig'ilgan bo'lim ham tekshirilsin
    for (const x of bor) await expect(menyu.getByRole("link", { name: x, exact: true })).toBeVisible();
    for (const x of yoq) await expect(menyu.getByRole("link", { name: x, exact: true })).toHaveCount(0);
    for (const [u, y, st] of soro) expect((await api(q, u, y, u === "POST" ? { name: "x1", code: "x1", scope: "bot", role: "owner" } : undefined)).status, `${email} ${u} ${y}`).toBe(st);
    if (yoq.includes("Ish haqi")) { await q.goto("/ish-haqi"); await expect(q.locator("#main")).toContainText("ruxsatingiz yo‘q"); }
    // O'zini egaga aylantira olmaydi
    const men = ev.find((u: { email: string }) => u.email === email);
    expect([403, 404]).toContain((await api(q, "PATCH", `/users/${men.id}`, { role: "owner" })).status);
    await c.close();
  }));
});

test("Bir vaqtda ikki kishi qaror qilsa, ikkinchisi ogohlantiriladi", async ({ browser }) => {
  const [a, b] = await Promise.all([browser.newPage(), browser.newPage()]);
  await Promise.all([a, b].map((x) => kirdi(x, "demo@aqillik.uz")));
  const { body } = await api(a, "POST", "/demo/event", { scenario: "after_hours" });
  await Promise.all([a, b].map((x) => x.goto(`/hodisalar/${body.id}`)));
  await b.getByRole("button", { name: "Yopish", exact: true }).click();
  await expect(dialog(b)).toBeVisible();
  await a.getByRole("button", { name: "Tekshiruvga olish" }).click();
  await saqla(a, "Tekshiruvga olish");
  await expect(a.getByText("Holat: Tekshiruvda")).toBeVisible();
  await dialog(b).locator("form").getByRole("button", { name: "Yopish", exact: true }).click();
  await expect(dialog(b).getByRole("alert")).toBeVisible();
  expect((await api(a, "GET", `/events/${body.id}`)).body.status).toBe("under_review");
});

test("Demo va haqiqiy tashkilot aralashmaydi", async ({ page: p }) => {
  await kirdi(p, "demo@aqillik.uz");
  await expect(p.getByText("Haqiqiy kamera, Telegram va 1C ulanmagan").filter({ visible: true })).toBeVisible();
  await p.goto("/integratsiyalar");
  await expect(p.getByRole("button", { name: "Kalit yaratish" })).toHaveCount(0);
  expect((await api(p, "POST", "/integrations/keys", { name: "x1", scope: "ingest" })).status).toBeGreaterThanOrEqual(400);
  const ev = (await api(p, "GET", "/events")).body.items[0].id;
  await p.getByRole("button", { name: "Tizimdan chiqish" }).click();
  await expect(p.getByRole("heading", { name: "Tizimga kirish" })).toBeVisible();
  await kirdi(p, "ega@rol.uz");
  expect((await api(p, "GET", `/events/${ev}`)).status).toBe(404);
  expect((await api(p, "POST", "/demo/event", { scenario: "after_hours" })).status).toBeGreaterThanOrEqual(400);
  await p.goto(`/hodisalar/${ev}`);
  await expect(p.locator("#main")).toContainText("Ma’lumot topilmadi");
});
