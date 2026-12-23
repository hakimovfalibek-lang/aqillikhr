import { devices, expect, test } from "@playwright/test";
import { api, dialog, kirdi, panel, saqla } from "./yordam";

const SAHIFA = ["/", "/hodisalar", "/kameralar", "/davomat", "/davomat?tab=tarix", "/face-id", "/xodimlar", "/hujjatlar", "/ish-haqi", "/integratsiyalar", "/audit", "/sozlamalar", "/sozlamalar?tab=omborlar", "/foydalanuvchilar", "/monitoring", "/arxiv", "/smenalar", "/ombor", "/solishtirish", "/hisobotlar", "/telegram", "/bildirishnomalar",
  "/ai-hisobotlar", "/ai-hisobotlar?tab=sozlama", "/moliya", "/moliya/daromad", "/moliya/xarajat", "/moliya/bolinmalar"];

for (const [nom, d] of [["telefon", devices["Pixel 7"]], ["planshet", { viewport: { width: 820, height: 1180 }, hasTouch: true }]] as const) {
  test(`${nom}: hech bir sahifa yon tomonga toshmaydi, xato yo'q`, async ({ browser }) => {
    const c = await browser.newContext({ ...d }), p = await c.newPage(), xato: string[] = [];
    p.on("pageerror", (e) => xato.push(e.message));
    await kirdi(p, "demo@aqillik.uz");
    p.on("console", (m) => { if (m.type() === "error") xato.push(m.text()); });
    const ev = (await api(p, "GET", "/events")).body.items[0].id, emp = (await api(p, "GET", "/employees")).body[0].id, pr = (await api(p, "GET", "/payroll/periods")).body[0].id, rep = (await api(p, "GET", "/reports?kind=monthly")).body.items[0].id;
    for (const u of [...SAHIFA, `/hodisalar/${ev}`, `/xodimlar/${emp}`, `/ish-haqi/${pr}`, `/ai-hisobotlar/${rep}`]) {
      await p.goto(u);
      await expect(p.locator("#main h1")).toBeVisible();
      await expect(p.locator("#main .skel")).toHaveCount(0);
      expect(await p.evaluate(() => document.documentElement.scrollWidth - innerWidth), u).toBeLessThanOrEqual(0);
      const kesik = await p.locator("#main .tbl td, #main .tbl button").evaluateAll((x) => x.filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > innerWidth + 1; }).length);
      if (nom === "telefon") expect(kesik, `${u}: ekrandan chiqqan katak`).toBe(0);
    }
    expect(xato).toEqual([]);
    await c.close();
  });
}

test("telefon: menyu va hodisa bo'yicha qaror", async ({ browser }) => {
  const c = await browser.newContext({ ...devices["Pixel 7"] }), p = await c.newPage();
  await kirdi(p, "demo@aqillik.uz");
  const { body } = await api(p, "POST", "/demo/event", { scenario: "after_hours" });
  await p.goto(`/hodisalar/${body.id}`);
  await expect(p.locator("#main h1")).toContainText(/№\d+/);
  await p.getByRole("button", { name: "Menyu" }).click();
  await expect(p.getByRole("button", { name: "Menyuni yopish" })).toBeFocused();
  await p.keyboard.press("Escape");
  await expect(p.getByRole("button", { name: "Menyu" })).toBeFocused();
  await p.getByRole("button", { name: "Menyu" }).click();
  await p.getByRole("navigation").getByRole("link", { name: "Hodisalar" }).click();
  await p.getByRole("link", { name: /Ish vaqtidan tashqari/ }).first().click();
  await p.getByRole("button", { name: "Noto‘g‘ri signal" }).click();
  await dialog(p).locator("textarea").fill("Qorovul aylanib chiqqan");
  await saqla(p, "Noto‘g‘ri signal");
  await expect(panel(p, "Qaror")).toContainText("Noto‘g‘ri signal");
  await expect(panel(p, "Tarix")).toContainText("Qorovul aylanib chiqqan");
  await c.close();
});

test("klaviatura: kirish, o'tkazib yuborish havolasi, dialog fokusi", async ({ page: p }) => {
  await p.goto("/");
  await expect(p.getByLabel("Email")).toBeFocused();
  await p.keyboard.type("demo@aqillik.uz");
  await p.keyboard.press("Tab");
  await p.keyboard.type("Sinov-parol-123");
  await p.keyboard.press("Enter");
  await expect(p.locator("#main h1")).toBeVisible();
  await p.goto("/xodimlar");
  await expect(p.getByRole("cell").first()).toBeVisible();
  await p.keyboard.press("Tab");
  await expect(p.getByRole("link", { name: "Asosiy qismga o‘tish" })).toBeFocused();
  await p.keyboard.press("Enter");
  await expect(p.locator("#main")).toBeFocused();
  const t = p.getByRole("button", { name: "Xodim qo‘shish" });
  await t.focus();
  await p.keyboard.press("Enter");
  await expect(dialog(p)).toBeVisible();
  for (let i = 0; i < 20; i++) await p.keyboard.press("Tab");
  expect(await p.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest("dialog"))).toBe(true);   // fokus dialogdan chiqmaydi
  await p.keyboard.press("Escape");
  await expect(dialog(p)).toHaveCount(0);
  await expect(t).toBeFocused();
});

test("server javob bermasa xato va qayta urinish ko'rinadi", async ({ page: p }) => {
  await kirdi(p, "demo@aqillik.uz");
  await p.route("**/api/v1/cameras", (r) => r.fulfill({ status: 503, contentType: "application/json", body: '{"error":{"code":"unavailable","message":"Server vaqtincha band."}}' }));
  await p.goto("/kameralar");
  await expect(p.getByText("Ma’lumotni yuklab bo‘lmadi")).toBeVisible();
  await p.unroute("**/api/v1/cameras");
  await p.getByRole("button", { name: "Qayta urinish" }).click();
  await expect(p.getByText("CAM-01", { exact: false }).first()).toBeVisible();
});
