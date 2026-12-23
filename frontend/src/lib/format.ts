// Barcha vaqtlar Asia/Tashkent (UTC+5, yozgi vaqt yo'q) bo'yicha ko'rsatiladi — brauzer mintaqasidan qat'i nazar.
import { lang, tx } from "./i18n";

const OFFSET = 5 * 3600_000;
const p2 = (n: number) => String(n).padStart(2, "0");
const local = (iso: string | number) => new Date(new Date(iso).getTime() + OFFSET);
const MONTHS = tx("format.months_short").split(","), SUM = tx("format.som");

export const time = (iso?: string | null) => { if (!iso) return "—"; const d = local(iso); return `${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}`; };
export const timeS = (iso: string) => `${time(iso)}:${p2(local(iso).getUTCSeconds())}`;
export const date = (iso?: string | null) => {
  if (!iso) return "—";
  const d = iso.length === 10 ? new Date(iso + "T00:00:00Z") : local(iso);
  return lang === "en" ? `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}` : `${p2(d.getUTCDate())}.${p2(d.getUTCMonth() + 1)}.${d.getUTCFullYear()}`;
};
export const dayShort = (iso: string) => { const d = iso.length === 10 ? new Date(iso + "T00:00:00Z") : local(iso); return `${d.getUTCDate()}${lang === "uz" ? "-" : " "}${MONTHS[d.getUTCMonth()]}`; };
export const dateTime = (iso?: string | null) => (iso ? `${date(iso)}, ${time(iso)}` : "—");
export const todayISO = (shift = 0) => new Date(Date.now() + OFFSET + shift * 86400_000).toISOString().slice(0, 10);
export const hourOf = (iso: string | number) => { const d = local(iso); return d.getUTCHours() + d.getUTCMinutes() / 60; };

/** Bugun — faqat soat, aks holda kun va soat. */
export const when = (iso?: string | null) => (!iso ? "—" : local(iso).toISOString().slice(0, 10) === todayISO() ? `${tx("format.today")}, ${time(iso)}` : `${dayShort(iso)}, ${time(iso)}`);
export const ago = (iso?: string | null) => {
  if (!iso) return tx("format.never");
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  return s < 60 ? tx("format.sec_ago", { 0: s }) : s < 3600 ? tx("format.min_ago", { 0: Math.floor(s / 60) }) : s < 86400 ? tx("format.hour_ago", { 0: Math.floor(s / 3600) }) : tx("format.day_ago", { 0: Math.floor(s / 86400) });
};

/** datetime-local maydoni ↔ server */
export const toInput = (iso?: string | null) => (iso ? local(iso).toISOString().slice(0, 16) : "");
export const fromInput = (v: string) => (v ? `${v}:00+05:00` : null);

/** Kasr belgisi: o'zbek va rusda vergul, inglizda nuqta. */
export const DOT = lang === "en" ? "." : ",";
/** Pul satr sifatida keladi va float'ga aylantirilmaydi. */
export function group(v?: string | number | null): string {
  if (v === null || v === undefined || v === "") return "—";
  const [i, f] = String(v).split(".");
  const frac = (f ?? "").replace(/0+$/, "");
  return i.replace(/\B(?=(\d{3})+(?!\d))/g, lang === "en" ? "," : "\u00a0") + (frac ? DOT + frac : "");
}
export const som = (v?: string | number | null) => (v === null || v === undefined || v === "" ? "—" : `${group(v)}\u00a0${SUM}`);
/** Grafik va katta raqamlar uchun qisqa ko'rinish: 1,68 mlrd. To'liq summa har doim yonida yoki title'da bo'ladi. */
export function short(v: string | number): string {
  const n = Number(v), a = Math.abs(n), f = (x: number, u: string) => `${x.toLocaleString("en", { maximumFractionDigits: x >= 100 ? 0 : x >= 10 ? 1 : 2 }).replace(".", DOT)}\u00a0${u}`;
  return (n < 0 ? "−" : "") + (a >= 1e9 ? f(a / 1e9, tx("format.bln")) : a >= 1e6 ? f(a / 1e6, tx("format.mln")) : a >= 1e3 ? f(a / 1e3, tx("format.ths")) : String(Math.round(a)));
}
/** Manfiy summa haqiqiy minus belgisi bilan. */
export const signed = (v: string | number) => (String(v).startsWith("-") ? "−" + group(String(v).slice(1)) : group(v));
const FULL = tx("format.months").split(",");
export const monthName = (iso: string) => `${FULL[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;
export const monthShort = (iso: string) => MONTHS[Number(iso.slice(5, 7)) - 1];
export const hours = (min: number) => { const h = Math.floor(min / 60), m = min % 60; return [h && tx("format.h", { 0: h }), (m || !h) && tx("format.m", { 0: m })].filter(Boolean).join(" "); };
export const hm = (min: number) => `${Math.floor(min / 60)}:${p2(min % 60)}`;
export const size = (b: number) => (b > 1048576 ? `${(b / 1048576).toFixed(1).replace(".", DOT)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
export const initials = (n: string) => n.split(/\s+/).slice(0, 2).map((x) => x[0]?.toUpperCase() ?? "").join("");
