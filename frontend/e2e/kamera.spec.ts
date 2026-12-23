import { expect, test } from "@playwright/test";
import { api, dialog, kirdi } from "./yordam";

test("Zona muharriri: chizish, saqlash, klaviatura bilan surish, o'chirish", async ({ page: p }) => {
  await kirdi(p, "zona@aqillik.uz");
  await p.goto("/kameralar");
  const karta = p.getByRole("article", { name: "Kirish koridori" });
  await expect(karta).toContainText("chizilmagan");
  await karta.getByRole("button", { name: "Zonalar" }).click();
  const cv = p.getByTestId("zone-canvas");
  await expect(cv.locator("img")).toBeVisible();
  const bos = async (x: number, y: number) => { const b = (await cv.boundingBox())!; await p.mouse.click(b.x + b.width * x, b.y + b.height * y); };
  await dialog(p).locator("[name=name]").fill("Nazorat chizig‘i");
  await bos(0.05, 0.4);
  await dialog(p).getByRole("button", { name: "Zonani saqlash" }).click();
  await expect(dialog(p).getByText("kamida 3 ta nuqta")).toBeVisible();
  for (const [x, y] of [[0.95, 0.4], [0.95, 0.95], [0.05, 0.95]]) await bos(x, y);
  const nuqta = dialog(p).getByRole("button", { name: /^1-nuqta/ });
  await nuqta.focus();
  await p.keyboard.press("Shift+ArrowUp");
  await dialog(p).getByRole("button", { name: "Zonani saqlash" }).click();
  await expect(p.getByText("Zona saqlandi")).toBeVisible();
  const cam = (await api(p, "GET", "/cameras")).body.find((c: { name: string }) => c.name === "Kirish koridori"), z = cam.zones[0];
  expect(z.polygon).toHaveLength(4);
  expect(z.polygon[0][1]).toBeCloseTo(0.35, 1);
  // Yangi chizilgan zona haqiqiy qutilardan yangi buzilishlar beradi
  expect((await api(p, "GET", `/demo/cameras/${cam.id}/cues`)).body.cues.filter((c: { type: string }) => c.type === "zone").length).toBeGreaterThan(0);
  await dialog(p).getByRole("button", { name: /o‘chirish/ }).click();
  await p.locator("dialog[open]").last().getByRole("button", { name: "O‘chirish", exact: true }).click();
  await expect(p.getByText("Zona o‘chirildi")).toBeVisible();
  expect((await api(p, "GET", `/demo/cameras/${cam.id}/cues`)).body.cues.filter((c: { type: string }) => c.type === "zone")).toHaveLength(0);
});

test("RTSP paroli brauzerdan chiqmaydi, ulanmagan kamera LIVE emas", async ({ page: p }) => {
  await kirdi(p, "ega@rol.uz");
  const c = (await api(p, "POST", "/cameras", { code: "R-1", name: "Darvoza" })).body, soro: string[] = [];
  p.on("request", (r) => soro.push(r.url() + (r.postData() ?? "")));
  await p.goto("/kameralar");
  const k = p.getByRole("article", { name: "Darvoza" });
  await expect(k.getByText("LIVE", { exact: true })).toHaveCount(0);
  await k.getByRole("button", { name: "Qanday ulanadi" }).click();
  await dialog(p).locator("[name=user]").fill("admin");
  await dialog(p).locator("[name=pass]").fill("m@xfiy/77");
  await expect(dialog(p).locator("pre")).toContainText("rtsp://admin:m%40xfiy%2F77@192.168.1.64:554/stream1");
  await p.keyboard.press("Escape");
  await p.goto(`/monitoring?kamera=${c.id}`);
  await expect(p.getByText("Bu kamera hali ulanmagan")).toBeVisible();
  await expect(p.locator("#main").getByText("LIVE", { exact: true })).toHaveCount(0);
  await expect(p.locator("#main")).toContainText("Mavjud emas");       // haqiqiy tashkilotda PPE va yiqilish modeli yo'q
  await expect(p.getByRole("region", { name: "Demo ssenariylar" })).toHaveCount(0);
  expect(soro.filter((x) => /xfiy/.test(decodeURIComponent(x)))).toEqual([]);
});

test("Tarmoq uzilsa o'qish qayta urinadi, yozish takrorlanmaydi", async ({ page: p }) => {
  await kirdi(p, "ega@rol.uz");
  let oqish = 0, yozish = 0;
  await p.route("**/api/v1/employees*", (r) => (r.request().method() === "GET" ? (++oqish < 3 ? r.abort() : r.continue()) : (yozish++, r.abort())));
  await p.goto("/xodimlar");
  await expect(p.getByText("Xodim qo‘shilmagan")).toBeVisible();
  expect(oqish).toBe(3);
  await p.getByRole("button", { name: "Xodim qo‘shish" }).first().click();
  await dialog(p).locator("[name=full_name]").fill("Sinov Xodim");
  await dialog(p).locator("[name=code]").fill("S-1");
  await dialog(p).getByRole("button", { name: "Saqlash" }).click();
  await expect(dialog(p).getByRole("alert")).toContainText("Server bilan aloqa yo‘q");
  await p.waitForTimeout(1500);
  expect(yozish).toBe(1);
});
