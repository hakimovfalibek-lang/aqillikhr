import { rich, tx } from "../lib/i18n";
import { useMutation, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ArrowUpDown, AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, Info, Loader2, RotateCw, X } from "lucide-react";
import { Children, cloneElement, createContext, isValidElement, useCallback, useContext, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ComponentProps, type ReactElement, type ReactNode } from "react";
import { Link } from "react-router";
import { ApiError } from "../lib/api";
import type { Tone } from "../lib/labels";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

// ---------- Tugma ----------
type Variant = "primary" | "secondary" | "ghost" | "danger";
const VAR: Record<Variant, string> = {
  primary: "bg-action text-white hover:bg-action-2 disabled:bg-action/40",
  secondary: "bg-panel text-ink border border-line-2 hover:border-ink-3 hover:bg-surface disabled:text-ink-3 disabled:bg-surface",
  ghost: "text-ink-2 hover:bg-raised disabled:text-ink-3",
  danger: "bg-danger text-white hover:bg-orange disabled:opacity-60",
};
export const btn = (v: Variant = "secondary", small = false) =>
  cx("inline-flex items-center justify-center gap-2 rounded-ctl font-medium whitespace-nowrap transition-colors", small ? "min-h-8 px-2.5 text-[0.875rem]" : "min-h-10 px-4", VAR[v]);

export function Button({ v = "secondary", small, busy, children, className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { v?: Variant; small?: boolean; busy?: boolean }) {
  return <button type="button" {...p} disabled={p.disabled || busy} aria-busy={busy || undefined} className={cx(btn(v, small), className)}>{busy && <Loader2 size={16} className="animate-spin" />}{children}</button>;
}
export function LinkButton({ v = "secondary", small, className, ...p }: ComponentProps<typeof Link> & { v?: Variant; small?: boolean }) {
  return <Link {...p} className={cx(btn(v, small), className as string)} />;
}

// ---------- Belgi ----------
const TONE: Record<Tone, [string, string]> = {
  blue: ["bg-blue-soft text-link", "bg-blue"], green: ["bg-green-soft text-green-dark", "bg-green"], amber: ["bg-amber-soft text-amber-dark", "bg-amber"],
  orange: ["bg-orange-soft text-orange-dark", "bg-orange"], gray: ["bg-raised text-ink-2", "bg-dot"],
};
export function Badge({ of, k, tone, children }: { of?: Record<string, { text: string; tone: Tone }>; k?: string; tone?: Tone; children?: ReactNode }) {
  const x = of && k ? of[k] : undefined;
  const [bg, dot] = TONE[tone ?? x?.tone ?? "gray"];
  return <span className={cx("inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-[0.8125rem] font-medium whitespace-nowrap", bg)}><span className={cx("size-1.5 rounded-full shrink-0", dot)} />{children ?? x?.text ?? k}</span>;
}

// ---------- Sahifa qismlari ----------
export function PageHead({ title, text, children, back }: { title: ReactNode; text?: ReactNode; children?: ReactNode; back?: { to: string; label: string } }) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        {back && <Link to={back.to} className="mb-1.5 inline-flex items-center gap-1 text-[0.875rem] text-ink-2 hover:text-ink no-print"><ChevronLeft size={16} />{back.label}</Link>}
        <h1>{title}</h1>
        {text && <p className="mt-1 max-w-[70ch] text-ink-2">{text}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2 no-print">{children}</div>}
    </header>
  );
}
export function Panel({ title, action, children, className, flush, id }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; flush?: boolean; id?: string }) {
  return (
    <section id={id} className={cx("rounded-panel border border-line bg-panel", className)}>
      {title && <div className="flex min-h-13 flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2"><h2>{title}</h2>{action}</div>}
      <div className={flush ? "overflow-x-auto" : "p-4"}>{children}</div>
    </section>
  );
}
type El = ReactElement<{ children?: ReactNode; "data-l"?: string }>;
const kids = (x: ReactNode) => Children.toArray(x).filter(isValidElement) as El[];
/** Jadval. Telefonda har katakka ustun nomi (data-l) qo'yiladi va qator kartochka bo'lib chiqadi. */
export function Tbl({ children, className }: { children: ReactNode; className?: string }) {
  const parts = kids(children), heads = kids(kids(parts.find((p) => p.type === "thead")?.props.children)[0]?.props.children).map((h) => (typeof h.props.children === "string" ? h.props.children : ""));
  return <table className={cx("tbl stack", className)}>{parts.map((p) => (p.type !== "tbody" ? p : cloneElement(p, {}, kids(p.props.children).map((tr) => cloneElement(tr, {}, kids(tr.props.children).map((td, i) => cloneElement(td, { "data-l": heads[i] ?? "" })))))))}</table>;
}
/** Saralanadigan ustun sarlavhasi. Holat URL'da: sort va order. */
export function Th({ k, f, children, className, first = "desc" }: { k: string; f: { get: (k: string) => string; set: (o: Record<string, string | null>) => void }; children: string; className?: string; first?: "asc" | "desc" }) {
  const on = f.get("sort") === k, dir = on ? f.get("order") || "desc" : null, flip = first === "desc" ? "asc" : "desc";
  return <th className={className} aria-sort={dir ? (dir === "asc" ? "ascending" : "descending") : "none"}><button type="button" className="inline-flex items-center gap-1 hover:text-ink" onClick={() => f.set(!on ? { sort: k, order: first } : dir === first ? { sort: k, order: flip } : { sort: null, order: null })}>{children}{dir === "asc" ? <ArrowUp size={13} /> : dir === "desc" ? <ArrowDown size={13} /> : <ArrowUpDown size={13} className="opacity-45" />}</button></th>;
}
export function DateRange({ from, to, onFrom, onTo }: { from: string; to: string; onFrom: (v: string) => void; onTo: (v: string) => void }) {
  return <div className="ranges">
    <label className="ctl range"><span>{tx("index.dan")}</span><input type="date" aria-label={tx("index.sanadan")} value={from} max={to || undefined} onChange={(e) => onFrom(e.target.value)} /></label>
    <label className="ctl range"><span>{tx("index.gacha")}</span><input type="date" aria-label={tx("index.sanagacha")} value={to} min={from || undefined} onChange={(e) => onTo(e.target.value)} /></label>
  </div>;
}
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="px-4 py-10 text-center"><p className="font-semibold">{title}</p>{children && <p className="mx-auto mt-1 max-w-[52ch] text-ink-2">{children}</p>}{action && <div className="mt-4 flex justify-center gap-2">{action}</div>}</div>;
}
export function Notice({ tone = "blue", children, action }: { tone?: Tone; children: ReactNode; action?: ReactNode }) {
  const I = tone === "blue" || tone === "gray" ? Info : tone === "green" ? CheckCircle2 : AlertTriangle;
  return <div role={tone === "orange" ? "alert" : undefined} className={cx("flex flex-wrap items-start gap-x-3 gap-y-2 rounded-ctl px-3.5 py-2.5", TONE[tone][0])}><I size={18} className="mt-0.5 shrink-0" /><div className="min-w-0 flex-1 basis-60 text-ink">{children}</div>{action}</div>;
}
export function Skeleton({ rows = 6 }: { rows?: number }) {
  return <div className="space-y-3 p-4" role="status" aria-label={tx("index.yuklanmoqda")}>{Array.from({ length: rows }, (_, i) => <div key={i} className="skel h-5" style={{ width: `${92 - ((i * 17) % 40)}%` }} />)}</div>;
}
/** So'rov holati: yuklanish, xato, ma'lumot — hammasi bir joyda. */
export function Query<T>({ q, rows, children }: { q: UseQueryResult<T>; rows?: number; children: (d: T) => ReactNode }) {
  if (q.data !== undefined) {
    return <>{q.isError && <div className="p-3"><Notice tone="amber">{rich("index.yangilab_bolmadi_oxirgi_olingan_malumot", { 0: (q.error as Error).message })}</Notice></div>}{children(q.data)}</>;
  }
  if (q.isError) {
    const e = q.error as ApiError;
    return <Empty title={e.status === 403 ? tx("common.bu_bolimga_ruxsatingiz_yoq") : e.status === 404 ? tx("index.malumot_topilmadi") : tx("index.malumotni_yuklab_bolmadi")} action={e.status !== 403 && e.status !== 404 && <Button onClick={() => q.refetch()} busy={q.isFetching}><RotateCw size={16} />{tx("common.qayta_urinish")}</Button>}>{e.message}</Empty>;
  }
  return <Skeleton rows={rows} />;
}
export function Pager({ d, onPage }: { d: { total: number; page: number; page_size: number }; onPage: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(d.total / d.page_size));
  return (
    <div className="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-[0.875rem] text-ink-2 no-print">
      <span>{rich("index.jami", { 0: d.total })}</span>
      {last > 1 && <div className="flex items-center gap-1"><Button small v="ghost" aria-label={tx("index.oldingi_sahifa")} disabled={d.page <= 1} onClick={() => onPage(d.page - 1)}><ChevronLeft size={18} /></Button><span >{d.page} / {last}</span><Button small v="ghost" aria-label={tx("index.keyingi_sahifa")} disabled={d.page >= last} onClick={() => onPage(d.page + 1)}><ChevronRight size={18} /></Button></div>}
    </div>
  );
}
export function Tabs<T extends string>({ value, items, onChange, label }: { value: T; items: [T, ReactNode][]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="mb-4 flex gap-1 overflow-x-auto border-b border-line no-print"
      onKeyDown={(e) => {
        const i = items.findIndex(([k]) => k === value), n = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : -1;
        if (n >= 0 && n < items.length) { onChange(items[n][0]); (e.currentTarget.children[n] as HTMLElement).focus(); }
      }}>
      {items.map(([k, t]) => <button key={k} role="tab" type="button" aria-selected={k === value} tabIndex={k === value ? 0 : -1} onClick={() => onChange(k)}
        className={cx("-mb-px min-h-10 border-b-2 px-3 font-medium whitespace-nowrap", k === value ? "border-blue text-ink" : "border-transparent text-ink-3 hover:text-ink")}>{t}</button>)}
    </div>
  );
}
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return <dl className="grid grid-cols-[minmax(110px,38%)_1fr] gap-x-3 gap-y-2">{items.map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-3">{k}</dt><dd className="min-w-0 break-words">{v ?? "—"}</dd></div>)}</dl>;
}

// ---------- Forma ----------
const ErrCtx = createContext<Record<string, string>>({});
export function Field({ label, name, hint, children, className }: { label: string; name: string; hint?: ReactNode; className?: string; children: (p: { id: string; name: string; className: string; "aria-invalid"?: boolean; "aria-describedby"?: string }) => ReactNode }) {
  const id = useId(), err = useContext(ErrCtx)[name];
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-[0.875rem] font-medium">{label}</label>
      {children({ id, name, className: "ctl", "aria-invalid": !!err || undefined, "aria-describedby": err || hint ? id + "h" : undefined })}
      {(err || hint) && <p id={id + "h"} className={cx("mt-1 text-[0.8125rem]", err ? "font-medium text-orange-dark" : "text-ink-3")}>{err ?? hint}</p>}
    </div>
  );
}
export type FormValues = Record<string, string>;
/** Boshqarilmaydigan forma: server qaytargan maydon xatolari tegishli maydon ostida chiqadi. */
export function Form({ onSubmit, submit, onCancel, children, danger, className, footer, full }: { full?: boolean; onSubmit: (v: FormValues, form: HTMLFormElement) => Promise<unknown>; submit: string; onCancel?: () => void; children: ReactNode; danger?: boolean; className?: string; footer?: ReactNode }) {
  const [fields, setFields] = useState<Record<string, string>>({}), [msg, setMsg] = useState(""), [busy, setBusy] = useState(false);
  return (
    <ErrCtx value={fields}>
      <form className={className} onSubmit={async (e) => {
        e.preventDefault();
        const f = e.currentTarget;
        setBusy(true); setMsg(""); setFields({});
        try { await onSubmit(Object.fromEntries([...new FormData(f)].filter(([, v]) => typeof v === "string").map(([k, v]) => [k, (v as string).trim()])), f); }
        catch (x) {
          const er = x as ApiError;
          setFields(er.fields ?? {});
          setMsg(er.message);
          requestAnimationFrame(() => f.querySelector<HTMLElement>("[aria-invalid=true]")?.focus());
        } finally { setBusy(false); }
      }}>
        <div className="space-y-4">{children}{msg && <Notice tone="orange">{msg}</Notice>}</div>
        <div className="mt-5 flex flex-wrap items-center justify-end gap-2">{footer}{onCancel && <Button onClick={onCancel}>{tx("common.bekor_qilish")}</Button>}<Button type="submit" className={full ? "w-full" : ""} v={danger ? "danger" : "primary"} busy={busy}>{submit}</Button></div>
      </form>
    </ErrCtx>
  );
}
export const nul = (v?: string) => (v ? v : null);

// ---------- Dialog ----------
export function Dialog({ title, onClose, children, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null), id = useId();
  // Yopilganda fokus dialogni ochgan tugmaga qaytadi
  useEffect(() => {
    const d = ref.current!, oldin = document.activeElement as HTMLElement | null;
    if (!d.open) d.showModal();
    return () => { d.close(); setTimeout(() => { if (oldin?.isConnected && (!document.activeElement || document.activeElement === document.body)) oldin.focus({ preventScroll: true }); }); };
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }} onMouseDown={(e) => e.target === ref.current && onClose()}
      className={cx("w-[calc(100vw-24px)] rounded-panel bg-panel p-0 text-ink shadow-[0_24px_60px_rgb(8_13_25/0.35)]", wide ? "max-w-[860px]" : "max-w-[520px]")}>
      <div className="flex items-center justify-between gap-3 border-b border-line py-3 pr-3 pl-5"><h2 id={id}>{title}</h2><Button v="ghost" small aria-label={tx("common.yopish")} onClick={onClose}><X size={18} /></Button></div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}

// ---------- Toast va tasdiqlash ----------
interface Ask { title: string; text: ReactNode; ok: string; danger?: boolean }
interface UI { toast: (m: string, tone?: "green" | "orange") => void; ask: (a: Ask) => Promise<boolean> }
const UICtx = createContext<UI>(null!);
export const useUI = () => useContext(UICtx);
export function UIProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; m: string; tone: "green" | "orange" }[]>([]);
  const [q, setQ] = useState<(Ask & { done: (v: boolean) => void }) | null>(null);
  const toast = useCallback<UI["toast"]>((m, tone = "green") => {
    const id = Math.random();
    setToasts((t) => [...t.slice(-2), { id, m, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "green" ? 4000 : 8000);
  }, []);
  const ask = useCallback<UI["ask"]>((a) => new Promise((done) => setQ({ ...a, done: (v) => { setQ(null); done(v); } })), []);
  return (
    <UICtx value={{ toast, ask }}>
      {children}
      {q && <Dialog title={q.title} onClose={() => q.done(false)}><div className="text-ink-2">{q.text}</div><div className="mt-5 flex justify-end gap-2"><Button onClick={() => q.done(false)}>{tx("common.bekor_qilish")}</Button><Button v={q.danger ? "danger" : "primary"} onClick={() => q.done(true)}>{q.ok}</Button></div></Dialog>}
      <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-4 left-4 z-50 flex flex-col items-end gap-2 no-print">
        {toasts.map((t) => <div key={t.id} data-theme="dark" className="toast pointer-events-auto flex max-w-[420px] items-start gap-2.5 rounded-ctl bg-navy px-4 py-3 text-white shadow-[0_10px_30px_rgb(8_13_25/0.3)]">{t.tone === "green" ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-green" /> : <AlertTriangle size={18} className="mt-0.5 shrink-0 text-orange" />}<span>{t.m}</span></div>)}
      </div>
    </UICtx>
  );
}
/** Amal + toast + keshni yangilash. */
export function useAct<A = void, R = unknown>(fn: (a: A) => Promise<R>, o: { ok?: string | ((r: R) => string); keys?: string[]; done?: (r: R, a: A) => void } = {}) {
  const qc = useQueryClient(), { toast } = useUI();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r, a) => { if (o.ok) toast(typeof o.ok === "string" ? o.ok : o.ok(r)); o.keys?.forEach((k) => qc.invalidateQueries({ queryKey: [k] })); o.done?.(r, a); },
    onError: (e) => toast(e.message, "orange"),
  });
}
export function useRefresh() { const qc = useQueryClient(); return (...keys: string[]) => keys.forEach((k) => qc.invalidateQueries({ queryKey: [k] })); }
