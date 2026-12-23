import { tx } from "./lib/i18n";
import { Banknote, BanknoteArrowDown, BanknoteArrowUp, Boxes, ChartNoAxesCombined, ChevronDown, Factory, CalendarClock, CalendarRange, Cctv, FileBarChart, FileClock, Film, GitCompareArrows, LayoutDashboard, Newspaper, LogOut, Menu, Plug, RotateCcw, ScanEye, Send, Settings, TriangleAlert, UserCog, Users, Warehouse, X, type LucideIcon } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router";
import { api } from "./lib/api";
import { useAuth, useMe } from "./lib/auth";
import type { Me } from "./lib/types";
import { Button, cx, useAct, useUI } from "./ui";
import { BellMenu } from "./ui/bell";
import { LangSwitch, ThemeToggle } from "./ui/look";
import { ModeTag } from "./ui/vision";

export const NAV: { title: string; fold?: boolean; items: { to: string; label: string; icon: LucideIcon; perm: string; main?: boolean; demo?: boolean }[] }[] = [
  { title: tx("layout.kuzatuv"), items: [
    { to: "/", label: tx("common.umumiy_korinish"), icon: LayoutDashboard, perm: "dashboard.view" },
    { to: "/monitoring", label: tx("common.jonli_monitoring"), icon: ScanEye, perm: "cameras.view", main: true },
    { to: "/kameralar", label: tx("common.kameralar"), icon: Cctv, perm: "cameras.view" },
    { to: "/hodisalar", label: tx("common.hodisalar"), icon: TriangleAlert, perm: "events.view" },
    { to: "/arxiv", label: tx("common.video_arxiv"), icon: Film, perm: "evidence.view" },
    { to: "/ombor", label: tx("common.ombor_korinishi"), icon: Warehouse, perm: "documents.view" },
    { to: "/hujjatlar", label: tx("common.hujjatlar"), icon: Boxes, perm: "documents.view" },
    { to: "/solishtirish", label: tx("common.1c_solishtirish"), icon: GitCompareArrows, perm: "events.view+documents.view" },
  ] },
  { title: tx("layout.people_pay"), items: [
    { to: "/xodimlar", label: tx("common.xodimlar"), icon: Users, perm: "employees.view" },
    { to: "/davomat", label: tx("layout.davomat_va_face_id"), icon: CalendarClock, perm: "attendance.view" },
    { to: "/smenalar", label: tx("common.smenalar"), icon: CalendarRange, perm: "attendance.view" },
    { to: "/ish-haqi", label: tx("common.ish_haqi"), icon: Banknote, perm: "payroll.view" },
  ] },
  { title: tx("layout.ai_reports"), items: [
    { to: "/ai-hisobotlar", label: tx("common.ai_hisobotlar"), icon: Newspaper, perm: "reports.view" },
    { to: "/hisobotlar", label: tx("common.jadvallar_eksporti"), icon: FileBarChart, perm: "attendance.view" },
    { to: "/moliya", label: tx("common.moliyaviy_korinish"), icon: ChartNoAxesCombined, perm: "finance.view", demo: true },
    { to: "/moliya/daromad", label: tx("common.daromadlar"), icon: BanknoteArrowUp, perm: "finance.view", demo: true },
    { to: "/moliya/xarajat", label: tx("common.xarajatlar"), icon: BanknoteArrowDown, perm: "finance.view", demo: true },
    { to: "/moliya/bolinmalar", label: tx("common.sex_va_omborlar"), icon: Factory, perm: "finance.view", demo: true },
  ] },
  { title: tx("common.sozlamalar"), fold: true, items: [
    { to: "/telegram", label: tx("common.telegram_xabarlari"), icon: Send, perm: "integrations.view" },
    { to: "/integratsiyalar", label: tx("common.integratsiyalar"), icon: Plug, perm: "integrations.view" },
    { to: "/foydalanuvchilar", label: tx("common.foydalanuvchilar"), icon: UserCog, perm: "users.manage" },
    { to: "/audit", label: tx("common.audit_jurnali"), icon: FileClock, perm: "audit.view" },
    { to: "/sozlamalar", label: tx("layout.general"), icon: Settings, perm: "" },
  ] },
];
export const may = (can: (...p: string[]) => boolean, perm: string) => !perm || can(...perm.split("+"));

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden="true"><path d="M4 11V4h7M21 4h7v7M28 21v7h-7M11 28H4v-7" fill="none" stroke="currentColor" strokeWidth="2.6" /><circle cx="16" cy="16" r="5.5" fill="#08C9F5" /></svg>
      <span className="font-label text-[1.5rem] leading-none font-bold">Aqillik <span className="text-cyan">HR</span></span>
    </span>
  );
}

const item = ({ isActive }: { isActive: boolean }) => cx("flex min-h-10 items-center gap-3 rounded-ctl px-3 text-[0.9375rem] lg:min-h-8", isActive ? "bg-raised font-medium text-ink shadow-[inset_3px_0_0_var(--color-blue)]" : "text-ink-2 hover:bg-navy-2 hover:text-ink");

function Side({ onClose }: { onClose?: () => void }) {
  const { can, setMe } = useAuth(), me = useMe(), nav = useNavigate();
  const at = useLocation().pathname, [folds, setFolds] = useState<Record<string, boolean>>(() => { try { return JSON.parse(localStorage.getItem("aq:menyu") ?? "{}"); } catch { return {}; } });
  // Ochiq sahifaning bo'limi doim ko'rinadi. "Sozlamalar" kam ishlatiladi, boshida yig'ilgan
  const shown = (g: (typeof NAV)[number]) => !(folds[g.title] ?? g.fold ?? false) || g.items.some((x) => (x.to === "/" ? at === "/" : at.startsWith(x.to)));
  const fold = (t: string, v: boolean) => { const n = { ...folds, [t]: v }; setFolds(n); localStorage.setItem("aq:menyu", JSON.stringify(n)); };
  const out = useAct(() => api.post("/auth/logout"), { done: () => { setMe(null); nav("/"); } });
  const sw = useAct((org_id: string) => api.post<Me>("/auth/switch-org", { org_id }), { done: (m) => { setMe(m); nav("/"); } });
  return (
    <div className="flex h-full flex-col border-r border-line bg-navy">
      <div className="flex h-14 shrink-0 items-center justify-between px-5"><Logo />{onClose && <button type="button" autoFocus aria-label={tx("layout.menyuni_yopish")} onClick={onClose} className="grid size-10 place-items-center rounded-ctl hover:bg-navy-2"><X size={20} /></button>}</div>
      <nav aria-label={tx("layout.asosiy_menyu")} className="flex-1 space-y-1.5 overflow-y-auto px-3 pb-2">
        {NAV.map((g) => {
          const xs = g.items.filter((x) => may(can, x.perm) && (!x.demo || me.org.is_demo));
          return xs.length > 0 && (
            <div key={g.title}>
              <button type="button" aria-expanded={shown(g)} onClick={() => fold(g.title, shown(g))} className="flex min-h-[26px] w-full items-center justify-between rounded-ctl px-3 text-left text-[0.8125rem] text-ink-3 hover:text-ink">{g.title}<ChevronDown size={14} className={cx("transition-transform", !shown(g) && "-rotate-90")} /></button>
              <ul hidden={!shown(g)} className="space-y-px">{xs.map((x) => <li key={x.to}><NavLink to={x.to} end={x.to === "/" || x.to === "/moliya"} className={(s) => cx(item(s), x.main && "!text-ink")}><x.icon size={18} className={cx("shrink-0", x.main && "text-person")} />{x.label}</NavLink></li>)}</ul>
            </div>
          );
        })}
      </nav>
      <div className="shrink-0 space-y-2 border-t border-line p-3">
        <div className="px-1 lg:hidden"><LangSwitch /></div>
        {me.organizations.length > 1 && (
          <label className="block px-1 text-[0.8125rem] text-ink-3">{tx("common.tashkilot")}<select className="mt-1 min-h-10 w-full rounded-ctl border border-line-2 bg-surface px-2 text-[0.9375rem]" value={me.org.id} disabled={sw.isPending} onChange={(e) => sw.mutate(e.target.value)}>
              {me.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}{o.is_demo ? tx("common.demo") : ""}</option>)}
            </select>
          </label>
        )}
        <div className="flex items-center gap-1">
          <span className="min-w-0 flex-1 px-3 py-1"><span className="block truncate leading-tight">{me.user.full_name}</span><span className="block truncate text-[0.8125rem] leading-tight text-ink-3">{me.role_label}</span></span>
          <button type="button" aria-label={tx("layout.tizimdan_chiqish")} title={tx("layout.tizimdan_chiqish")} onClick={() => out.mutate()} className="grid size-10 shrink-0 place-items-center rounded-ctl text-ink-2 hover:bg-navy-2 hover:text-ink"><LogOut size={18} /></button>
        </div>
      </div>
    </div>
  );
}

/** Doim ko'rinib turadi: qaysi tashkilot demo ekani hech qachon noaniq qolmasin. */
function DemoBar() {
  const me = useMe(), { can } = useAuth(), { ask } = useUI(), nav = useNavigate(), qc = useQueryClient();
  const reset = useAct(() => api.post("/demo/reset"), { ok: tx("layout.demo_malumotlar_boshlangich_holatga_qaytdi"), done: () => { qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" && q.queryKey[0] !== "tracks" }); nav("/"); } });
  return (
    <>
      <ModeTag mode="demo" /><p className="min-w-0 flex-1 text-[0.875rem]"><b className="font-medium">{me.org.name}.</b> <span className="text-ink-2">{tx("layout.namuna_yozuvlar_haqiqiy_kamera_telegram")}</span></p>
      {can("org.manage") && <Button small busy={reset.isPending} onClick={async () => (await ask({ title: tx("layout.demoni_tiklash"), text: tx("layout.siz_kiritgan_barcha_demo_ozgarishlar"), ok: tx("layout.tiklash") })) && reset.mutate()}><RotateCcw size={15} />{tx("layout.demoni_tiklash")}</Button>}
    </>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const me = useMe(), [open, setOpen] = useState(false), loc = useLocation(), menu = useRef<HTMLButtonElement>(null);
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [loc.pathname]);
  useEffect(() => {
    if (!open) return;
    const f = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", f);
    return () => { window.removeEventListener("keydown", f); requestAnimationFrame(() => menu.current?.focus({ preventScroll: true })); };
  }, [open]);
  return (
    <div className="min-h-dvh lg:pl-60 print:pl-0">
      <a href="#main" className="sr-only z-50 rounded bg-panel px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2">{tx("layout.asosiy_qismga_otish")}</a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 lg:block no-print"><Side /></aside>
      <div inert={open} className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-line bg-navy px-3 lg:hidden no-print">
        <button ref={menu} type="button" aria-label={tx("layout.menyu")} aria-expanded={open} onClick={() => setOpen(true)} className="grid size-10 place-items-center rounded-ctl hover:bg-navy-2"><Menu size={22} /></button><Logo className="flex-1" /><ThemeToggle /><BellMenu />
      </div>
      {open && <div className="fixed inset-0 z-40 lg:hidden no-print" role="dialog" aria-modal="true" aria-label={tx("layout.menyu")}><div className="absolute inset-0 bg-midnight/60" onClick={() => setOpen(false)} /><div className="absolute inset-y-0 left-0 w-[280px] max-w-[86vw]"><Side onClose={() => setOpen(false)} /></div></div>}
      <div inert={open} className="sticky top-0 z-20 hidden h-14 items-center gap-3 border-b border-line bg-surface/95 px-7 backdrop-blur-sm lg:flex no-print">{me.org.is_demo ? <DemoBar /> : <span className="flex-1 truncate font-medium">{me.org.name}</span>}<LangSwitch /><ThemeToggle /><BellMenu /></div>
      {me.org.is_demo && <div className="flex flex-wrap items-center gap-2 border-b border-amber/40 bg-amber-soft px-4 py-2 lg:hidden no-print"><DemoBar /></div>}
      {me.org.is_demo && <p className="print-only font-bold">{tx("layout.demo_malumotlar")}</p>}
      <main id="main" inert={open} tabIndex={-1} className={cx("mx-auto px-4 py-5 outline-none lg:px-7 lg:py-6", loc.pathname === "/monitoring" ? "max-w-[1920px]" : "max-w-[1440px]")}>{children}</main>
    </div>
  );
}
