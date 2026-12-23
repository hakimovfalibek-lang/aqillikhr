import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium, expect, test, type Page } from "@playwright/test";
import { api, dialog, kirdi, panel, saqla } from "./yordam";

/** Brauzerning getUserMedia oqimiga rasmdan yasalgan video beriladi. Haqiqiy veb-kamera va jonli odam EMAS. */
const NAMUNA = process.env.FACE_SAMPLES ?? "", d = mkdtempSync(join(tmpdir(), "aq-yuz-"));
test.skip(!existsSync(join(NAMUNA, "real1.jpg")), "FACE_SAMPLES berilmagan");

function kamera(rasm: string) {
  const o = join(d, `${rasm}.y4m`), j = join(d, `${rasm}.png`);
  // EXIF burilishi qo'llanadi, 3:4 vertikal kadr. Qora hoshiya qo'shilmaydi: tiriklik modeli uni "rasm cheti" deb ko'radi.
  execFileSync(process.env.BACKEND_PYTHON ?? "python", ["-c", "import sys\nfrom PIL import Image, ImageOps\ni=ImageOps.exif_transpose(Image.open(sys.argv[1])).convert('RGB'); w=i.width; h=min(i.height,w*4//3); i.crop((0,0,w,h)).resize((int(720*w/h)//2*2,720)).save(sys.argv[2])", join(NAMUNA, `${rasm}.jpg`), j]);
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-loop", "1", "-i", j, "-t", "1", "-r", "10", "-pix_fmt", "yuv420p", o]);
  return o;
}
async function bilan(rasm: string, ish: (p: Page) => Promise<void>) {
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${kamera(rasm)}`] });
  const p = await b.newPage({ baseURL: "http://127.0.0.1:8790" });
  try { await kirdi(p, "ega@yuz.uz"); await ish(p); } finally { await b.close(); }
}
async function tekshir(p: Page, natija: RegExp) {
  await p.goto("/face-id");
  await p.getByRole("button", { name: "Kamerani yoqish" }).click();
  await p.getByRole("button", { name: "Yuzni tekshirish" }).click();
  await expect(p.locator("[aria-live=assertive]")).toContainText(natija, { timeout: 40_000 });
}

test("Face ID: rozilik, ro'yxat, tanish, begona va soxta rasm", async () => {
  let id = "";
  await bilan("real1", async (p) => {
    id = (await api(p, "POST", "/employees", { full_name: "Yuz Sinovi", code: "Y-1", hired_on: "2026-01-01" })).body.id;
    await p.goto(`/xodimlar/${id}`);
    await panel(p, "Face ID").getByRole("button", { name: "Rozilikni qayd etish" }).click();
    await dialog(p).locator("[name=document_ref]").fill("Rozilik №7, 01.12.2026");
    await saqla(p, "Rozilikni qayd etish");
    await panel(p, "Face ID").getByRole("button", { name: /yuz|ro‘yxat/i }).first().click();
    await dialog(p).getByRole("button", { name: "Kamerani yoqish" }).click();
    await dialog(p).getByRole("button", { name: "Ro‘yxatga olish" }).click();
    await expect(p.getByText("Yuz ro‘yxatga olindi")).toBeVisible({ timeout: 40_000 });
  });
  await bilan("other", (p) => tekshir(p, /Tanilmadi/));
  await bilan("spoof1", (p) => tekshir(p, /Tiriklikdan o‘tmadi/));
  await bilan("real2", async (p) => {
    await tekshir(p, /Yuz Sinovi/);
    await expect(panel(p, "Tekshiruv bosqichlari")).toContainText(/ball 0\.\d\d|ball 1\.00/);
    await p.goto("/davomat");
    const qator = p.getByRole("row", { name: /Yuz Sinovi/ });
    await expect(qator).toContainText("Face ID");
    await expect(qator).toContainText("Tasdiq kutmoqda");   // bu yerda jonli odam yo'q, surat: tasdiqsiz ish haqiga o'tmasligi shart
  });
});
