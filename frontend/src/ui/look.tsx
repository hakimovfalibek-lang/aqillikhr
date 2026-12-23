import { Monitor, Moon, Sun } from "lucide-react";
import { api } from "../lib/api";
import { lang, LANGS, setLang, tx, type Lang } from "../lib/i18n";
import { useTheme, type Choice } from "../lib/theme";
import type { Me } from "../lib/types";
import { cx } from "./index";

const NAME: Record<Lang, string> = { uz: "O‘zbekcha", ru: "Русский", en: "English" };

/** Til: brauzerda ham, hisobda ham saqlanadi (hisobot va Telegram xabarlari ham shu tilda). Kirmagan odamda faqat brauzerda. */
async function pick(l: Lang, signed: boolean) {
  if (signed) await api.put("/auth/preferences", { language: l }).catch(() => undefined);   // sayt javob bermasa ham interfeys tili almashadi
  else try { sessionStorage.setItem(FRESH, l); } catch { /* shaxsiy rejim */ }
  setLang(l);
}

const FRESH = "aq:til-yangi";
/** Kirish sahifasida hozirgina tanlangan til kirgandan keyin hisobga yoziladi. Umumiy kompyuterda oldingi odamdan qolgan til esa yozilmaydi. */
export async function keepPicked(m: Me): Promise<Me> {
  let l: string | null = null;
  try { l = sessionStorage.getItem(FRESH); sessionStorage.removeItem(FRESH); } catch { /* shaxsiy rejim */ }
  return l && l !== m.user.language ? api.put<Me>("/auth/preferences", { language: l }) : m;
}

export function LangSwitch({ signed = true, full }: { signed?: boolean; full?: boolean }) {
  return (
    <div role="group" aria-label={tx("look.language")} className={cx("inline-flex rounded-ctl border border-line-2 p-0.5", full && "w-full max-w-sm")}>
      {LANGS.map((l) => (
        <button key={l} type="button" lang={l} title={NAME[l]} aria-label={NAME[l]} aria-pressed={l === lang} onClick={() => l !== lang && void pick(l, signed)}
          className={cx("min-h-8 rounded-[4px] px-2 text-[0.8125rem] font-medium", full && "min-h-10 flex-1 text-[0.9375rem]", l === lang ? "bg-raised text-ink" : "text-ink-3 hover:text-ink")}>{full ? NAME[l] : l.toUpperCase()}</button>
      ))}
    </div>
  );
}

/** Ixcham almashtirgich: hozirgi ko'rinishning teskarisiga o'tkazadi. */
export function ThemeToggle() {
  const { theme, setTheme } = useTheme(), t = theme === "dark" ? tx("look.to_light") : tx("look.to_dark");
  return <button type="button" aria-label={t} title={t} onClick={() => setTheme(theme === "dark" ? "light" : "dark")} className="grid size-10 shrink-0 place-items-center rounded-ctl text-ink-2 hover:bg-raised hover:text-ink">{theme === "dark" ? <Sun size={19} /> : <Moon size={19} />}</button>;
}

export function ThemePicker() {
  const { choice, setTheme } = useTheme();
  const items: [Choice, string, typeof Sun][] = [["system", tx("look.system"), Monitor], ["light", tx("look.light"), Sun], ["dark", tx("look.dark"), Moon]];
  return (
    <div role="group" aria-label={tx("look.theme")} className="inline-flex w-full max-w-sm rounded-ctl border border-line-2 p-0.5">
      {items.map(([k, t, Icon]) => <button key={k} type="button" aria-pressed={k === choice} onClick={() => setTheme(k)} className={cx("inline-flex min-h-10 flex-1 items-center justify-center gap-1.5 rounded-[4px] px-1 text-[0.875rem] whitespace-nowrap", k === choice ? "bg-raised font-medium text-ink" : "text-ink-3 hover:text-ink")}><Icon size={16} />{t}</button>)}
    </div>
  );
}
