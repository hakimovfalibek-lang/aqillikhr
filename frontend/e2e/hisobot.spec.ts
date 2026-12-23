import { expect, test } from "@playwright/test";
import { api, dialog, kirdi, saqla } from "./yordam";

/** Modul 16. Demo tashkilotda agentning to'liq yo'li: o'zi tuzgan tarix → qo'lda tuzish → sayt, Telegram ko'rinishi, PDF, Excel → kritik signal va takror → jadval va ruxsatlar. */
test("AI hisobotlar: tuzish, kanallar, kritik signal, qayta tuzish", async ({ page: p }) => {
  await kirdi(p, "hisobot@aqillik.uz");
  await expect(p.getByRole("heading", { name: "AI hisobot", exact: true })).toBeVisible();     // umumiy ko'rinishdagi blok
  await p.getByRole("navigation", { name: "Asosiy menyu" }).getByRole("link", { name: "AI hisobotlar" }).click();
  const tarix = p.locator("tbody tr");
  await expect(tarix).toHaveCount(7);                                                           // hech kim so'ramasdan jadval bo'yicha tuzilganlar
  await expect(p.getByText("Keyingisi:")).toHaveCount(3);

  await p.getByRole("button", { name: "Kunlik hisobotni hozir tuzish" }).click();
  await expect(p.getByRole("heading", { name: /^Kunlik hisobot:/ })).toBeVisible();
  for (const x of ["1. Qisqa xulosa", "2. Asosiy ko‘rsatkichlar", "3. Muhim hodisalar", "4. Moliyaviy xulosa", "5. O‘zgarishlar va taqqoslash", "6. Tahliliy kuzatuvlar", "7. Tavsiya etilgan amallar", "8. Manba va cheklovlar"]) await expect(p.getByRole("heading", { name: x })).toBeVisible();
  await expect(p.getByText("DEMO: xulosa qoidalar asosida tuzilgan, AI modeli ulanmagan.")).toBeVisible();
  const kanal = p.locator("aside").filter({ hasText: "Kanallar" }).locator("section").first();
  await expect(kanal).toContainText("Joylangan");
  await expect(kanal.getByText("Tayyor")).toHaveCount(2);
  await expect(kanal).toContainText("Demo, yuborilmagan");
  await expect(p.getByText("Yetkazilgan")).toHaveCount(0);                                      // demo hech qachon yetkazildi demaydi

  // Telegram ko'rinishi rolga qarab o'zgaradi
  const tg = p.getByTestId("tg-matn");
  await expect(tg).toContainText("DEMO");
  await expect(tg).toContainText("Daromad:");
  await p.getByLabel("Kim uchun").selectOption("manager");
  await expect(tg).not.toContainText("Daromad:");
  await expect(tg).toContainText("Hodisalar:");

  // To'rt kanalda bitta raqam
  const id = p.url().split("/").pop()!, r = (await api(p, "GET", `/reports/${id}`)).body, m = Object.fromEntries(r.report.metrics.map((x: { key: string; text: string }) => [x.key, x.text]));
  await p.getByLabel("Kim uchun").selectOption("");
  await expect(tg).toContainText(`Hodisalar: ${m.incidents}`);
  await expect(p.locator("dl").filter({ hasText: "Yangi hodisalar" }).locator("dd").first()).toHaveText(m.incidents);
  for (const [nom, ext] of [["PDF", "pdf"], ["Excel", "xlsx"]]) {
    const [f] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: nom, exact: true }).click()]);
    expect(f.suggestedFilename()).toBe(`aqillik-hr-daily-${r.code}.${ext}`);
  }

  await p.getByRole("button", { name: "Qayta tuzish" }).click();
  await dialog(p).getByRole("button", { name: "Qayta tuzish" }).click();
  await expect(p.getByRole("heading", { name: "Nusxalar" })).toBeVisible();
  await expect(p).not.toHaveURL(new RegExp(id));

  // Kritik signal: birinchisi hisobot, ikkinchisi takror
  await p.goto("/ai-hisobotlar");
  await p.getByRole("button", { name: "Kamera uzilishi signali" }).click();
  await expect(p.getByRole("heading", { name: /^Kamera bilan aloqa uzildi/ })).toBeVisible();
  await expect(p.getByText("4. Moliyaviy")).toHaveCount(0);
  const birinchi = p.url();
  await p.goto("/ai-hisobotlar");
  await p.getByRole("button", { name: "Kamera uzilishi signali" }).click();
  await expect(p.getByText(/Takror signal\. Yangi xabar yuborilmadi/)).toBeVisible();
  await expect(p).toHaveURL(birinchi);
  await expect(p.getByText("1 ta, alohida yuborilmagan")).toBeVisible();

  // Filtr va qidiruv
  await p.goto("/ai-hisobotlar");
  await p.getByRole("button", { name: "Haftalik tahlil", exact: true }).click();
  await expect(tarix).toHaveCount(2);
  await p.getByRole("button", { name: "Barchasi", exact: true }).click();
  await p.getByLabel("Qidirish").fill("uzildi");
  await expect(tarix).toHaveCount(1);
  await expect(p).toHaveURL(/q=uzildi/);
});

test("AI hisobotlar: jadval, ruxsat va tanlangan davr", async ({ page: p }) => {
  await kirdi(p, "zona@aqillik.uz");
  await p.goto("/ai-hisobotlar?tab=sozlama");
  const kunlik = p.locator("form").filter({ hasText: "Shu soatgacha bo‘lgan kun" });
  await expect(kunlik.getByLabel("Soat (Toshkent)")).toHaveValue("20:00");
  await kunlik.getByLabel("Soat (Toshkent)").fill("18:30");
  await kunlik.getByRole("button", { name: "Saqlash" }).click();
  await expect(p.getByText(/Saqlandi\. Keyingisi: .*18:30/)).toBeVisible();
  await p.reload();
  await expect(kunlik.getByLabel("Soat (Toshkent)")).toHaveValue("18:30");
  await expect(p.getByText("AI modeli ulanmagan.")).toBeVisible();

  await p.goto("/ai-hisobotlar");
  await p.getByRole("button", { name: "Hisobot tuzish" }).click();
  await dialog(p).getByLabel("Turi").selectOption("financial");
  await saqla(p, "Tuzish");
  await expect(p.getByRole("heading", { name: /^Moliyaviy tahlil:/ })).toBeVisible();
  await expect(p.getByRole("heading", { name: /Muhim hodisalar/ })).toHaveCount(0);

  // Haqiqiy tashkilot: moliya yo'q, demo tugmalari yo'q, DEMO belgisi yo'q
  const c = await p.context().browser()!.newContext(), q = await c.newPage();
  await kirdi(q, "ega@rol.uz");
  await q.goto("/ai-hisobotlar");
  await expect(q.getByRole("heading", { name: "Tarix" })).toBeVisible();
  await expect(q.getByText("Agentni sinab ko‘rish")).toHaveCount(0);
  await q.getByRole("button", { name: "Hisobot tuzish" }).click();
  await expect(dialog(q).getByLabel("Turi").locator("option", { hasText: "Moliyaviy" })).toHaveCount(0);
  await saqla(q, "Tuzish");
  await expect(q.getByText(/Moliyaviy modul hozircha faqat demo/)).toBeVisible();
  await expect(q.locator("[data-mode=demo]")).toHaveCount(0);
  await c.close();
});
