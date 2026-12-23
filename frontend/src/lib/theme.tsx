import { useSyncExternalStore } from "react";

/** Mavzu: tizimniki (prefers-color-scheme) yoki qo'lda tanlangan. <html data-theme> ni birinchi bo'yashdan oldin index.html dagi qisqa kod qo'yadi, bu yerda faqat o'zgarishlar. */
export type Choice = "system" | "light" | "dark";
const KEY = "aq:mavzu", media = window.matchMedia("(prefers-color-scheme: light)"), subs = new Set<() => void>();
const read = (): Choice => { try { const v = localStorage.getItem(KEY); return v === "light" || v === "dark" ? v : "system"; } catch { return "system"; } };
let choice = read();
const actual = (): "light" | "dark" => (choice === "system" ? (media.matches ? "light" : "dark") : choice);

function apply() {
  const m = actual();
  document.documentElement.dataset.theme = m;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", m === "light" ? "#f4f6fa" : "#0b1220");
  subs.forEach((f) => f());
}
media.addEventListener("change", () => choice === "system" && apply());
window.addEventListener("storage", (e) => { if (e.key === KEY) { choice = read(); apply(); } });      // boshqa oynada almashtirilsa
apply();

export function setTheme(c: Choice) {
  choice = c;
  try { if (c === "system") localStorage.removeItem(KEY); else localStorage.setItem(KEY, c); } catch { /* shaxsiy rejim */ }
  apply();
}
const sub = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const useTheme = () => ({ choice: useSyncExternalStore(sub, () => choice), theme: useSyncExternalStore(sub, actual), setTheme });
