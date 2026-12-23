import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { api, dialog, kirdi, panel, saqla, toldir } from "./yordam";

/** Yakuniy taqdimot ssenariysi: 20 qadam va moliyaviy zanjir. Tashqi kalit, Telegram yoki haqiqiy kamera ishlatilmaydi. Alohida demo tashkilotda. */
test.describe.configure({ mode: "serial" });
let p: Page, ochiq = 0, zona = "", nomuvofiq = "";
const xato: string[] = [], menyu = () => p.getByRole("navigation", { name: "Asosiy menyu" }), oqim = () => p.getByRole("region", { name: "Jonli signallar" }), pleyer = () => p.getByTestId("demo-player");
const vaqt = async () => Number(await pleyer().getAttribute("data-time")), otkaz = (s: number) => p.getByLabel("Video vaqti").fill(String(Number((Math.round(s * 20) / 20).toFixed(2))));
const som = (s: string) => Number(s.replace(/[^\d−-]/g, "").replace("−", "-"));
const fin = async (k: string) => som(await p.locator(`[data-exact=${k}]`).innerText());

test.beforeAll(async ({ browser }) => {
  p = await browser.newPage({ acceptDownloads: true });
  p.on("pageerror", (e) => xato.push(e.message));
  p.on("response", (r) => { if (r.status() >= 400 && r.status() !== 401 && r.url().includes("/api/")) xato.push(`${r.status()} ${r.url()}`); });
});
test.afterAll(async () => { await p.close(); });

test("1-2. Kirish va umumiy ko'rinish", async () => {
  await kirdi(p, "taqdimot@aqillik.uz");
  await expect(p).toHaveURL(/\/$/);
  await expect(p.locator("#main h1")).toHaveText("Umumiy ko‘rinish");
  await expect(p.getByRole("button", { name: "Demoni tiklash" })).toBeVisible();
  const d = (await api(p, "GET", "/dashboard")).body, k = p.getByLabel("Asosiy ko‘rsatkichlar");
  for (const [nom, v] of [["Hozir ishda", d.attendance.working_now], ["Ishlayotgan kameralar", d.cameras.online + d.cameras.demo], ["Bugungi qoidabuzarliklar", d.incidents.today], ["Ish haqi, ", Number(d.month_pay.total).toLocaleString("ru-RU").replace(/\s/g, "\u00a0")]] as const)
    await expect(k.getByRole("link", { name: new RegExp(`^${nom}`) })).toContainText(String(v));
  await expect(k.getByRole("link")).toHaveCount(4);                       // bosh sahifada ko'pi bilan to'rtta raqam
  await expect(panel(p, "So‘nggi hodisalar").getByRole("listitem")).toHaveCount(d.incidents.highlights.length);
  await expect(panel(p, "Bugungi davomat")).toContainText("Kechikdi");
  await expect(panel(p, "Tezkor amallar").getByRole("link")).toHaveCount(3);
  ochiq = d.incidents.unresolved;
  await p.goto("/hodisalar?tab=tahlil");
  const belgi = p.getByRole("region", { name: "Bugungi tasma" }).getByRole("button").first();   // tasma interaktiv
  await belgi.click();
  await expect(belgi).toHaveAttribute("aria-pressed", "true");
});

test("3-6. Jonli monitoring: demo video, haqiqiy odam aniqlash", async () => {
  await menyu().getByRole("link", { name: "Jonli monitoring" }).click();
  await expect(p.locator("#main h1")).toHaveText("Jonli monitoring");
  await p.getByLabel("Kamera", { exact: true }).selectOption({ label: "Asosiy zal" });
  await expect(pleyer()).toContainText("DEMO");
  await expect(p.locator("#main").getByText("LIVE", { exact: true })).toHaveCount(0);       // demo hech qachon LIVE emas
  await expect.poll(vaqt, { timeout: 20_000 }).toBeGreaterThan(1.5);
  await expect.poll(async () => Number(await pleyer().getAttribute("data-boxes"))).toBeGreaterThan(0);
  await expect(pleyer().getByText(/^Odam №\d+/).first()).toBeVisible();
  await expect(oqim().getByRole("listitem").first()).toContainText("Odam paydo bo‘ldi");
  await p.getByRole("button", { name: "To‘xtatish" }).click();
  await expect(p.getByRole("button", { name: "Ijro etish" })).toBeVisible();
  await p.waitForTimeout(300);                                                             // oxirgi chizilgan kadr ham yetib kelsin
  const t = await vaqt();
  await p.waitForTimeout(500);
  expect(await vaqt()).toBe(t);
});

test("7. Haqiqiy transport aniqlash", async () => {
  await p.getByRole("list", { name: "Kameralar" }).getByRole("button", { name: /Yuklash hovlisi/ }).click();
  const { id } = (await api(p, "GET", "/cameras")).body.find((c: { name: string }) => c.name === "Yuklash hovlisi"), c = (await api(p, "GET", `/demo/cameras/${id}/cues`)).body.cues.find((x: { type: string }) => x.type === "vehicle");
  await expect(pleyer()).toBeVisible();
  await otkaz(Math.max(0, c.t - 1));
  const oldin = await oqim().getByRole("listitem").count();
  await expect(oqim().getByRole("listitem").filter({ hasText: "Transport aniqlandi" }).first()).toContainText(/ishonch 0,\d\d/, { timeout: 15_000 });
  await expect(pleyer().getByText(/^(Yengil avto|Velosiped|Yuk mashinasi)/).first()).toBeVisible();
  expect(oldin).toBeGreaterThan(0);
});

test("8. Zona buzilishi: obyekt chegarani kesib o'tganda", async () => {
  const cam = (await api(p, "GET", "/cameras")).body.find((c: { name: string }) => c.name === "Asosiy zal"), q = (await api(p, "GET", `/demo/cameras/${cam.id}/cues`)).body.cues.find((x: { type: string }) => x.type === "zone");
  await p.getByLabel("Kamera", { exact: true }).selectOption({ label: "Asosiy zal" });
  await expect(pleyer()).toBeVisible();
  const nechta = async () => (await api(p, "GET", "/monitoring")).body.insights.zone.value, oldin = await nechta();
  await otkaz(q.t - 2);
  const javob = await p.waitForResponse((r) => r.url().endsWith("/demo/cue") && r.request().postDataJSON().cue_id === q.id, { timeout: 15_000 });
  zona = (await javob.json()).id;
  const signal = oqim().locator(`[data-event="${zona}"]`);
  await expect(signal).toContainText("Odam taqiqlangan zonaga kirdi");
  await expect(signal).toContainText("Kritik");
  expect(await nechta()).toBe(oldin + 1);
});

test("9-10. Himoya vositasi va yiqilish simulyatsiyasi", async () => {
  for (const [tugma, nom] of [["Kaska yo‘q", "Kaska kiyilmagan"], ["Yiqilish", "Odam yiqildi"]]) {
    await p.getByRole("region", { name: "Demo ssenariylar" }).getByRole("button", { name: tugma }).click();
    await expect(oqim().getByRole("listitem").first()).toContainText(nom);
    await expect(oqim().getByRole("listitem").first()).toContainText("DEMO");
    await expect(oqim().getByRole("listitem").first()).not.toContainText("ishonch");   // model yo'q, ball ham yo'q
    await expect(pleyer().getByText(/^DEMO: /)).toBeVisible();
  }
  await expect(panel(p, "AI holati")).toContainText("Simulyatsiya: model yo‘q");
  await expect(p.locator("#main")).not.toContainText(/aniqlik\s*\d+\s*%/i);
});

test("11-13. Signal o'z dalilini ochadi, smena ko'rinadi", async () => {
  await oqim().locator(`[data-event="${zona}"]`).getByRole("link").first().click();
  await expect(p).toHaveURL(new RegExp(zona));
  const e = (await api(p, "GET", `/events/${zona}`)).body, d = p.locator("section[aria-label=Dalil]");
  await expect(d).toHaveAttribute("data-media", `${e.media.key}@${e.media.at}`);      // aynan shu hodisaning videosi va lahzasi
  await expect(d).toHaveAttribute("data-track", String(e.track_id));
  await expect.poll(vaqt).toBeCloseTo(e.media.at, 0);
  await expect(d.getByText(new RegExp(`^Odam №${e.track_id}`))).toBeVisible();
  await expect(p.getByRole("navigation", { name: "Hodisa zanjiri" }).getByRole("link")).toHaveCount(5);
  await expect(panel(p, "O‘sha paytda smenada")).toBeVisible();
  await expect(panel(p, "Moliyaviy ta’sir")).toContainText("tovar miqdori va qiymatini bildirmaydi");   // signalning o'zi pul emas
});

test("14-18. 1C hujjati, menejer qarori va ko'rsatkichlar", async () => {
  await p.goto("/solishtirish");
  await p.getByRole("button", { name: "Hujjatsiz chiqim" }).click();
  await expect(p.getByText(/hodisa №\d+ yaratildi/)).toBeVisible();
  await p.goto("/moliya");
  await p.getByRole("button", { name: "Omborda nomuvofiqlik" }).click();
  await p.getByRole("link", { name: /hodisani ochish/ }).click();
  nomuvofiq = p.url().match(/hodisalar\/([\w-]+)/)![1];
  await expect(panel(p, "Hujjat tekshiruvi")).toContainText("Hujjatga mos emas");
  await expect(panel(p, "Hujjat tekshiruvi").getByLabel("Miqdor: mos emas")).toBeVisible();

  await p.goto(`/hodisalar/${zona}`);
  const oldin = (await api(p, "GET", "/dashboard")).body.incidents.unresolved;
  expect(oldin).toBeGreaterThan(ochiq);
  await panel(p, "Qaror").getByRole("button", { name: "Noto‘g‘ri signal" }).click();
  await dialog(p).locator("textarea").fill("Rejadagi tozalash ishi");
  await saqla(p, "Noto‘g‘ri signal");
  await expect(panel(p, "Qaror")).toContainText("Noto‘g‘ri signal");
  await p.reload();
  await expect(panel(p, "Qaror")).toContainText("Noto‘g‘ri signal");
  await expect(panel(p, "Tarix")).toContainText("Rejadagi tozalash ishi");
  const [d, m, e] = await Promise.all(["/dashboard", "/monitoring", "/events?status=new&status=under_review"].map((u) => api(p, "GET", u)));
  expect([d.body.incidents.unresolved, m.body.insights.open_incidents.value, e.body.total]).toEqual([oldin - 1, oldin - 1, oldin - 1]);   // uch joyda bitta son
  await p.goto("/hodisalar?tab=tahlil");
  await expect(panel(p, "Menejer qarorlari")).toContainText("Rejadagi tozalash ishi");
});

test("19-20. Bildirishnoma, arxiv va hisobotlar", async () => {
  await p.getByRole("button", { name: /^Bildirishnomalar, \d+/ }).last().click();
  await expect(p.getByRole("dialog", { name: "Bildirishnomalar" })).toContainText("Hujjatga mos kelmagan harakat");
  await p.getByRole("button", { name: "Hammasini ko‘rish" }).click();
  await p.getByRole("button", { name: /Hammasi o‘qildi/ }).click();
  await expect(p.getByRole("button", { name: "Bildirishnomalar, 0 ta o‘qilmagan" }).last()).toBeVisible();
  await p.goto("/arxiv");
  await expect(p.locator("#main li img").first()).toBeVisible();
  await p.goto("/hisobotlar");
  for (const nom of ["Kamera hodisalari", "Hodisalar va qarorlar", "1C solishtirish", "Davomat", "Daromad va xarajatlar (demo)", "Sex va omborlar natijasi (demo)"]) {
    const [f] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: `${nom}: yuklab olish` }).click()]);
    expect(readFileSync(await f.path()).subarray(0, 2).toString()).toBe("PK");
  }
});

test("Moliya: hodisa → xavf → taklif → tasdiq → natija", async () => {
  await p.goto("/moliya");
  const n0 = await fin("net"), x0 = await fin("expenses");
  expect(await fin("revenue") - x0).toBe(n0);
  await p.goto(`/hodisalar/${nomuvofiq}`);
  const m = panel(p, "Moliyaviy ta’sir");
  await expect(m).toContainText("Hujjatda 8, kuzatuvda 11. Farq 3 quti.");
  await m.getByRole("button", { name: "Bahoni qabul qilish" }).click();
  await expect(p.getByTestId("xavf")).toContainText("186 000");
  await expect(m.getByRole("button", { name: "Zarar taklifini yuborish" })).toHaveCount(0);           // tasdiqlanmagan hodisadan taklif chiqmaydi
  await expect(m).toContainText("tasdiqlashi kerak");
  await p.goto("/moliya");
  expect(await fin("net")).toBe(n0);                                                                  // xavf natijani o'zgartirmaydi
  await expect(panel(p, "Ehtimoliy xavf: hal qilinmagan hodisalar")).toContainText("186 000");
  await p.goto(`/hodisalar/${nomuvofiq}`);
  await panel(p, "Qaror").getByRole("button", { name: "Tasdiqlash" }).click();
  await toldir(p, { confirmed_kind: "Tovar nomuvofiqligi", note: "Uch quti hujjatsiz chiqqan" });
  await saqla(p, "Tasdiqlash");
  await m.getByRole("button", { name: "Zarar taklifini yuborish" }).click();
  await toldir(p, { note: "Inventarizatsiya dalolatnomasi №4" });
  await saqla(p, "Taklifni yuborish");
  await expect(m).toContainText("Tasdiq kutmoqda");
  await p.goto("/moliya");
  expect(await fin("net")).toBe(n0);                                                                  // kutayotgan taklif ham
  await p.goto("/moliya/xarajat?status=pending&origin=incident");
  await p.getByRole("button", { name: /Quti 60×40, 3 birlik/ }).click();
  await expect(dialog(p)).toContainText("Uch quti hujjatsiz chiqqan");
  await dialog(p).getByRole("button", { name: "Tasdiqlash" }).click();
  await expect(dialog(p)).toContainText("Tasdiqlangan");
  await p.keyboard.press("Escape");
  await p.goto("/moliya");
  expect([await fin("expenses"), await fin("net")]).toEqual([x0 + 186_000, n0 - 186_000]);
  await p.goto(`/hodisalar/${nomuvofiq}`);
  await expect(m).toContainText("Tasdiqlangan");
});

test("Moliya: simulyatsiya, yozuv, storno va bo'linma filtri", async () => {
  await p.goto("/moliya");
  const n = await fin("net");
  const [r] = await Promise.all([p.waitForResponse((x) => x.url().endsWith("/demo/finance")), p.getByRole("button", { name: "Daromad keldi" }).click()]), summa = Number((await r.json()).amount);
  await expect.poll(() => fin("net")).toBe(n + summa);
  await p.goto("/moliya/xarajat");
  await p.getByRole("button", { name: "Namuna xarajat" }).click();
  await expect(dialog(p).locator("[name=category] option", { hasText: "Ish haqi" })).toHaveCount(0);   // ish haqi ikki marta hisoblanmasin
  await toldir(p, { category: "Ta’mirlash", unit_id: "Asosiy ombor", amount: "1 250 000", description: "Eshik ta'miri", action: "Darhol tasdiqlansin" });
  await saqla(p);
  await p.goto("/moliya");
  await expect.poll(() => fin("net")).toBe(n + summa - 1_250_000);
  await p.goto("/moliya/xarajat?q=Eshik");
  await p.getByRole("button", { name: "Eshik ta'miri" }).click();
  await expect(dialog(p).getByRole("button", { name: "Storno qilish" })).toBeDisabled();               // sababsiz storno yo'q
  await dialog(p).locator("textarea").fill("Hisob bekor qilindi");
  await dialog(p).getByRole("button", { name: "Storno qilish" }).click();
  await expect(dialog(p)).toContainText("Storno qilingan");
  await expect(dialog(p)).toContainText("Hisob bekor qilindi");
  await p.keyboard.press("Escape");
  await p.goto("/moliya");
  await expect.poll(() => fin("net")).toBe(n + summa);
  let jami = 0;
  for (const b of ["Barcha sexlar", "Barcha omborlar", "Taqsimlanmagan"]) {
    await p.getByLabel("Bo‘linma").selectOption({ label: b });
    const s = (await api(p, "GET", `/finance/overview?unit=${{ "Barcha sexlar": "workshop", "Barcha omborlar": "warehouse", Taqsimlanmagan: "none" }[b]}`)).body.totals.net;
    await expect.poll(() => fin("net")).toBe(Number(s));
    jami += Number(s);
  }
  expect(jami).toBe(n + summa);                                                                       // bo'linmalar + taqsimlanmagan = jami
  await p.goto("/moliya/bolinmalar");
  await expect(p.getByRole("row", { name: /Jami tashkilot/ })).toContainText((n + summa).toLocaleString("ru").replace(/\s/g, "\u00a0"));
});

test("Ish haqi yakunlanganda bitta xarajat, so'ng demo tiklanadi", async () => {
  await p.goto("/moliya");
  const n = await fin("net");
  await p.getByRole("link", { name: "Davrni ko‘rish" }).click();
  await expect(p.getByRole("button", { name: "Yakunlash" })).toBeVisible();
  const jami = Number((await api(p, "GET", "/payroll/periods")).body[0].total);
  await p.getByRole("button", { name: "Yakunlash" }).click();
  await saqla(p, "Yakunlash");
  await expect(p.locator("#main header")).toContainText("Yakunlangan");
  await p.goto("/moliya");
  await expect.poll(() => fin("net")).toBe(n - jami);
  await p.goto("/moliya/xarajat?origin=payroll");
  await expect(p.locator("#main tbody tr")).toHaveCount(1);
  await p.getByRole("button", { name: "Demoni tiklash" }).click();
  await saqla(p, "Tiklash");
  await expect(p.getByText("Demo ma’lumotlar boshlang‘ich holatga qaytdi")).toBeVisible({ timeout: 20_000 });
  await expect(p.locator("#main h1")).toHaveText("Umumiy ko‘rinish");
  await expect.poll(async () => (await api(p, "GET", "/dashboard")).body.incidents.unresolved).toBe(ochiq);
  expect((await api(p, "GET", `/events/${zona}`)).status).toBe(404);
  expect(xato.filter((x) => !x.includes(zona))).toEqual([]);                                          // butun ssenariyda sahifa va API xatosi yo'q
});
