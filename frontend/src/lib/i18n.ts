import type { ReactNode } from "react";
import { createElement, Fragment } from "react";

/** Uch til. Matnlar src/locales/*.json da, kalit bir xil. Lug'at ilova yuklanishidan OLDIN olinadi (main.tsx),
 *  shuning uchun modul darajasidagi doimiylar ham to'g'ri tilda bo'ladi. Til almashganda sahifa qayta yuklanadi, URL dagi holat saqlanadi. */
export type Lang = "uz" | "ru" | "en";
export const LANGS: Lang[] = ["uz", "ru", "en"];
const KEY = "aq:til";
const FILES: Record<Lang, () => Promise<{ default: Record<string, string> }>> = { uz: () => import("../locales/uz.json"), ru: () => import("../locales/ru.json"), en: () => import("../locales/en.json") };
let dict: Record<string, string> = {}, plural = new Intl.PluralRules("uz");
export let lang: Lang = "uz";

const known = (x?: string | null): x is Lang => LANGS.includes(x as Lang);
const stored = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
export const picked = () => known(stored());

/** Tanlov: shu brauzerda saqlangani, bo'lmasa o'zbekcha. Kirgandan keyin hisobdagi til ustun (lib/auth.tsx). Brauzer tiliga qaralmaydi:
 *  inglizcha Windows ishlatadigan menejer sayti kutilmaganda inglizcha ochilmasin. */
export async function loadLang() {
  const s = stored();
  lang = known(s) ? s : "uz";
  dict = (await FILES[lang]()).default;
  plural = new Intl.PluralRules(lang);
  document.documentElement.lang = lang;
}
export function setLang(l: Lang) { try { localStorage.setItem(KEY, l); } catch { /* shaxsiy rejim: faqat shu sahifada */ } if (l !== lang) location.reload(); }

/** {0} — qiymat. {0|событие|события|событий} — qiymatga mos so'z shakli (one | few | many, ingliz tilida one | other). */
function word(n: unknown, forms: string[]) {
  const k = plural.select(Math.abs(Number(String(n).replace(/[\s\u00a0,]/g, "")) || 0));
  return forms.length === 2 ? forms[k === "one" ? 0 : 1] : forms[k === "one" ? 0 : k === "few" ? 1 : 2];
}
type Vars = Record<string, unknown>;
const HOLE = /\{(\d+)((?:\|[^{}|]*)*)\}/g;

export function tx(key: string, v?: Vars): string {
  const s = dict[key] ?? key;
  return v ? s.replace(HOLE, (_, i: string, f: string) => (f ? word(v[i], f.slice(1).split("|")) : String(v[i] ?? ""))) : s;
}
/** Ichida element (havola, qalin so'z) bor gap. Element tarjimadagi o'z o'rniga tushadi. */
export function rich(key: string, v: Vars): ReactNode {
  const s = dict[key] ?? key, out: ReactNode[] = [];
  let at = 0;
  for (const m of s.matchAll(HOLE)) {
    if (m.index > at) out.push(s.slice(at, m.index));
    out.push(m[2] ? word(v[m[1]], m[2].slice(1).split("|")) : (v[m[1]] as ReactNode));
    at = m.index + m[0].length;
  }
  if (at < s.length) out.push(s.slice(at));
  return out.every((x) => typeof x === "string" || typeof x === "number") ? out.join("") : createElement(Fragment, null, ...out);
}
