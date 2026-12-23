import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { api, boshqar, dialog, kirdi, otganOy, panel, saqla, toldir, type Xabar } from "./yordam";

/** 13 qadamli qabul ssenariysi. Har amal foydalanuvchi kabi interfeys orqali bajariladi. */
test.describe.configure({ mode: "serial" });
let p: Page, hodisa = "", kalit = { bot: "", ingest: "" };
const O = otganOy();

test.beforeAll(async ({ browser }) => { p = await browser.newPage({ acceptDownloads: true }); });
test.afterAll(async () => { await p.close(); });

test("1-2. Kirish, bo'sh tashkilot va sozlash", async () => {
  await kirdi(p, "ega@navoiy.uz");
  await expect(panel(p, "Ishga tushirish")).toContainText("0 / 5 bajarildi");
  await expect(p.getByRole("button", { name: "Demoni tiklash" })).toHaveCount(0);
  await expect(p.getByRole("link", { name: "Moliyaviy ko‘rinish" })).toHaveCount(0);   // moliya moduli faqat demoda

  await p.goto("/sozlamalar?tab=omborlar");
  await p.getByRole("button", { name: /Ombor qo‘shish/ }).first().click();
  await toldir(p, { code: "A", name: "Ombor A", work_start: "00:00", work_end: "00:01" });  // kamera hodisasi doim ish vaqtidan tashqari bo'lsin
  await saqla(p);
  await expect(p.getByRole("cell", { name: /Ombor A/ })).toBeVisible();

  await p.goto("/sozlamalar?tab=smenalar");
  await p.getByRole("button", { name: /Smena qo‘shish/ }).first().click();
  await toldir(p, { name: "Kunduzgi", start_time: "08:00", end_time: "17:00", break_minutes: "60", grace_minutes: "10" });
  await saqla(p);
  await expect(p.getByRole("cell", { name: /Kunduzgi/ })).toBeVisible();

  await p.goto("/xodimlar");
  await p.getByRole("button", { name: "Xodim qo‘shish" }).first().click();
  await toldir(p, { full_name: "Alisher Karimov", code: "X-001", position: "Omborchi", warehouse_id: "Ombor A", shift_id: "Kunduzgi", hired_on: O.bosh, daily_rate: "200000" });
  await saqla(p);
  await expect(p.getByRole("cell", { name: /Alisher Karimov/ })).toBeVisible();

  await p.goto("/kameralar");
  await p.getByRole("button", { name: "Kamera qo‘shish" }).first().click();
  await toldir(p, { code: "CAM-1", name: "Ombor A", warehouse_id: "Ombor A", zone_type: "Yuklash", zone: "Darvoza 1" });
  await saqla(p);
  await expect(p.getByText("Hali ulanmagan")).toBeVisible();   // signal kelmaguncha "onlayn" deyilmaydi
});

test("Bot ulanadi: kalit, bir martalik kod, test xabari", async () => {
  await p.goto("/integratsiyalar");
  await expect(panel(p, "Telegram bot")).toContainText("Ulanmagan");
  for (const [k, nom] of [["ingest", "Kamera"], ["bot", "Telegram bot"]] as const) {
    await p.getByRole("button", { name: "Kalit yaratish" }).click();
    await toldir(p, { scope: nom, name: `Sinov ${k}` });
    await saqla(p, "Kalit yaratish");
    kalit[k] = (await dialog(p).locator("code").innerText()).split("=")[1];
    await saqla(p, "Yozib oldim");
  }
  await expect(panel(p, "Qurilma kalitlari")).not.toContainText(kalit.bot);   // to'liq kalit qayta ko'rinmaydi
  await boshqar("bot", kalit);
  await expect(panel(p, "Telegram bot").getByText("Ulangan", { exact: true })).toBeVisible({ timeout: 30_000 });
  await p.goto("/telegram");
  await p.getByRole("button", { name: "Mening Telegramimni ulash" }).click();
  const buyruq = await dialog(p).locator("code").innerText();
  await boshqar("yoz", { chat: 42, matn: buyruq });
  await expect(p.getByText("Telegramingiz ulandi")).toBeVisible();   // oyna o'zi yopiladi
  await expect(dialog(p)).toHaveCount(0);
  await expect(panel(p, "Xabar oluvchilar")).toContainText("Sardor Aliyev", { timeout: 30_000 });
  await p.getByRole("button", { name: "Test xabari yuborish" }).click();
  await expect.poll(async () => (await boshqar<Xabar[]>("telegram")).filter((x) => x.chat_id === 42).length, { timeout: 20_000 }).toBeGreaterThan(1);
  await expect(panel(p, "Telegram xabarlari jurnali")).toContainText("Yetkazildi", { timeout: 20_000 });
});

test("3-6. Kamera haqiqiy hodisa yuboradi, saytda dalil bilan ochiladi", async () => {
  await p.goto("/kameralar");
  await boshqar("kamera");
  await expect(p.getByText("Onlayn")).toBeVisible({ timeout: 60_000 });
  // Jonli monitoring: LIVE faqat haqiqiy kadr kelganda, qutilar shu kadrniki
  await p.goto("/monitoring");
  await expect(p.getByTestId("live-player")).toHaveAttribute("data-state", "live", { timeout: 30_000 });
  await expect(p.locator("#main").getByText("LIVE", { exact: true }).first()).toBeVisible();
  await expect.poll(async () => Number(await p.getByTestId("live-player").getAttribute("data-boxes")), { timeout: 30_000 }).toBeGreaterThan(0);
  await p.goto("/kameralar");
  await expect.poll(() => p.locator("#main img").first().evaluate((i: HTMLImageElement) => i.naturalWidth), { timeout: 40_000 }).toBeGreaterThan(300);
  await p.goto("/");
  const qator = panel(p, "So‘nggi hodisalar").getByRole("link", { name: /Ish vaqtidan tashqari harakat/ }).first();
  await expect(qator).toBeVisible({ timeout: 40_000 });   // sahifa yangilanmasdan o'zi chiqadi
  await qator.click();
  await expect(p.locator("#main h1")).toContainText("Ish vaqtidan tashqari harakat");
  hodisa = p.url().split("/").pop()!;
  await expect(panel(p, "Kamera ma’lumoti")).toContainText(/yolox_tiny/);
  await expect(p.locator("section[aria-label=Dalil]").getByRole("button", { name: "Klip" })).toBeVisible({ timeout: 40_000 });
  await p.locator("section[aria-label=Dalil]").getByRole("button", { name: "Rasm" }).click();
  await expect.poll(() => p.locator("section[aria-label=Dalil] img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(300);
  // Dalil faqat sessiya bilan ochiladi
  const { body } = await api(p, "GET", `/events/${hodisa}`), dalil = `/api/v1/events/${hodisa}/evidence/${body.evidence_items[0].id}`;
  expect((await fetch(new URL(dalil, p.url()))).status).toBe(401);
  const klip = body.evidence_items.find((x: { kind: string }) => x.kind === "video"), r = await p.request.get(`/api/v1/events/${hodisa}/evidence/${klip.id}`);
  expect(r.headers()["content-type"]).toBe("video/mp4");
  expect((await r.body()).subarray(4, 8).toString()).toBe("ftyp");
  await p.goto("/monitoring");
  await expect(p.getByTestId("live-player")).toHaveAttribute("data-state", "live", { timeout: 30_000 });
  await boshqar("kamera-ochir");
  await expect(p.getByTestId("live-player")).not.toHaveAttribute("data-state", "live", { timeout: 20_000 });
  // Kamera o'chsa, ekran va sarlavhada LIVE qolmaydi. Signallar ro'yxatidagi LIVE hodisa haqiqiy kameradan kelganini bildiradi
  await expect(p.getByRole("region", { name: "Asosiy ekran" }).getByText("LIVE", { exact: true })).toHaveCount(0, { timeout: 25_000 });
  await expect(p.locator("#main header").getByText("LIVE", { exact: true })).toHaveCount(0);
});

test("12. Telegram xabari saytdagi shu hodisaga olib keladi", async () => {
  test.skip(!hodisa);
  const x = (await boshqar<Xabar[]>("telegram")).find((y) => y.tugmalar?.includes(hodisa))!;
  expect(x.chat_id).toBe(42);
  expect(x.rasm).toBeGreaterThan(5000);
  const url = JSON.parse(x.tugmalar!).inline_keyboard.flat().find((t: { url?: string }) => t.url).url as string;
  expect(url).toBe(`https://hr.example.uz/hodisalar/${hodisa}`);   // PUBLIC_URL; sinovda domen yo'q, shu yo'l mahalliy ochiladi
  await p.goto(new URL(url).pathname);
  await expect(p.locator("#main h1")).toContainText("Ish vaqtidan tashqari harakat");
  await expect(panel(p, "Telegram xabari")).toContainText("Yetkazildi");
});

test("7-8. Menejer qarori saqlanadi va auditga yoziladi", async () => {
  test.skip(!hodisa);
  const q = panel(p, "Qaror");
  await q.getByLabel("Mas’ul").selectOption({ label: "Sardor Aliyev (Egasi)" });
  await expect(p.getByText("Mas’ul yangilandi")).toBeVisible();
  await q.getByRole("button", { name: "Tekshiruvga olish" }).click();
  await saqla(p, "Tekshiruvga olish");
  await expect(q).toContainText("Tekshiruvda");
  await q.getByRole("button", { name: "Tasdiqlash" }).click();
  await expect(dialog(p)).toContainText("biror xodimning aybi haqida emas");
  await toldir(p, { confirmed_kind: "Xavfsizlik qoidasi buzilishi", note: "Kechqurun darvoza ochiq qolgan" });
  await saqla(p, "Tasdiqlash");
  await expect(q).toContainText("Xavfsizlik qoidasi buzilishi");
  await p.reload();
  await expect(panel(p, "Qaror")).toContainText("Tasdiqlangan");
  await expect(panel(p, "Tarix")).toContainText("Kechqurun darvoza ochiq qolgan");
  await p.goto("/audit");
  await expect(p.locator("#main")).toContainText("Sardor Aliyev (Egasi)");
  await expect(p.locator("#main tbody tr").filter({ hasText: /hodisa|holat/i }).first()).toBeVisible();
});

test("9. 1C fayli yuklanadi, tovar harakati hujjat bilan solishtiriladi", async () => {
  const n = new Date(Date.now() + 5 * 3600e3), s = n.toISOString(), sana = `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)} ${s.slice(11, 16)}`;
  await p.goto("/hujjatlar?import=1");
  await dialog(p).locator("input[type=file]").setInputFiles({ name: "1c.csv", mimeType: "text/csv",
    buffer: Buffer.from(`Вид документа;Номер;Дата;Склад;Артикул;Номенклатура;Количество;Ответственный\nРасход;501;${sana};Ombor A;Q-10;Quti 40×30;12;Alisher Karimov\nРасход;502;yomon-sana;Ombor A;Q-10;Quti;3;\n`) });
  await expect(dialog(p)).toContainText("1 ta yangi hujjat");
  await expect(dialog(p)).toContainText("3-qator");   // xatoli qator yashirilmaydi
  await saqla(p, "1 ta hujjatni yuklash");
  await expect(p.getByRole("cell", { name: /Chiqim №501/ })).toBeVisible();

  const yubor = (miqdor: string, izoh: string) => boshqar<{ hodisa_id: string }>("hodisa", { matn: izoh, turi: "goods_movement", yonalish: "outgoing", miqdor, mahsulot_kodi: "Q-10" });
  const mos = await yubor("12", "12 ta quti chiqdi"), farq = await yubor("15", "15 ta quti chiqdi"), kam = await boshqar<{ hodisa_id: string }>("hodisa", { matn: "Quti chiqdi", turi: "goods_movement", yonalish: "outgoing" });
  await p.goto(`/hodisalar/${mos.hodisa_id}`);
  await expect(panel(p, "Hujjat tekshiruvi")).toContainText("Hujjat bilan mos");
  await p.goto(`/hodisalar/${farq.hodisa_id}`);
  await expect(panel(p, "Hujjat tekshiruvi")).toContainText("Hujjatga mos emas");
  await expect(panel(p, "Hujjat tekshiruvi").getByLabel("Miqdor: mos emas")).toBeVisible();
  await p.goto(`/hodisalar/${kam.hodisa_id}`);
  await expect(panel(p, "Hujjat tekshiruvi")).toContainText("Qo‘lda tekshirish kerak");
});

test("10-11. Davomat ish haqiga o'tadi, Excel va PDF yuklanadi", async () => {
  for (const [kun, chiqish] of [[O.kun[0], "19:00"], [O.kun[1], "17:00"]]) {
    await p.goto("/davomat");
    await p.getByRole("button", { name: "O‘tgan kunni kiritish" }).click();
    await toldir(p, { employee_id: "Alisher Karimov", check_in_at: `${kun}T08:00`, check_out_at: `${kun}T${chiqish}`, reason: "Terminal o'rnatilmagan" });
    await saqla(p);
    await expect(p.getByText("Davomat kiritildi")).toBeVisible();
    await expect(dialog(p)).toHaveCount(0);
  }
  await p.goto("/ish-haqi");
  await p.getByRole("button", { name: "Davr yaratish" }).first().click();
  await toldir(p, { name: "Sinov oyi", start_date: O.bosh, end_date: O.oxir });
  await saqla(p, "Yaratish va hisoblash");
  // 2 kun × 200 000 = 400 000: 10 soat ishlagan kun ham bitta kun, qo'shimcha soat pulga ko'paytirilmaydi
  const q = p.getByRole("row", { name: /Alisher Karimov/ }).first();
  await expect(q).toContainText(/2 \/ 2\d kun/);
  await expect(q).toContainText("200 000");
  await expect(q).toContainText("400 000");
  await p.getByRole("button", { name: "Bonus yoki ushlanma" }).click();
  await toldir(p, { employee_id: "Alisher Karimov", kind: "Bonus", amount: "100000", reason: "Oylik KPI" });
  await saqla(p, "Qo‘shish");
  await expect(q).toContainText("500 000");
  for (const [tugma, sig] of [["Excel", "PK"], ["PDF", "%PDF"]]) {
    const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: tugma, exact: true }).click()]);
    const b = readFileSync(await d.path());
    expect(b.subarray(0, sig.length).toString()).toBe(sig);
    expect(b.length).toBeGreaterThan(2000);
  }
  await p.getByRole("button", { name: "Yakunlash" }).click();
  await saqla(p, "Yakunlash");
  await expect(p.locator("#main header")).toContainText("Yakunlangan");
  await expect(p.getByRole("button", { name: "Bonus yoki ushlanma" })).toHaveCount(0);   // yakunlangach o'zgarmaydi
});

test("13. Backend va bot qayta ishga tushsa ham hammasi joyida", async () => {
  const davr = p.url();
  await boshqar("backend-ochir");
  await p.goto("about:blank");
  await boshqar("backend-yoq");
  await boshqar("bot-qayta");
  await p.goto(davr);   // sessiya ham saqlanadi, qayta kirish shart emas
  await expect(p.getByRole("row", { name: /Alisher Karimov/ }).first()).toContainText("500 000");
  if (hodisa) { await p.goto(`/hodisalar/${hodisa}`); await expect(panel(p, "Qaror")).toContainText("Tasdiqlangan"); }
  await p.goto("/hujjatlar");
  await expect(p.getByRole("cell", { name: /Chiqim №501/ })).toBeVisible();
  const org = (await api(p, "GET", "/organization")).body;      // bu yerda qayta yonish tekshiriladi, takror pauzasi emas (u bot/tests/test_bot.py da)
  expect((await api(p, "PUT", "/organization", { name: org.name, settings: { alert_pause_seconds: 0 } })).status).toBe(200);
  const oldin = (await boshqar<Xabar[]>("telegram")).length;
  await boshqar("hodisa", { matn: "Odam paydo bo'ldi (7 kishi)" });
  await expect.poll(async () => (await boshqar<Xabar[]>("telegram")).length, { timeout: 25_000 }).toBe(oldin + 1);
});
