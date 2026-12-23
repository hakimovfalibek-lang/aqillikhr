import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { date, DOT, hours, som, time, todayISO } from "../lib/format";
import { DAYS } from "../lib/labels";
import { tx } from "../lib/i18n";
import type { MonthCalendar, PayLine } from "../lib/types";
import { Badge, cx, Field, Notice, Panel, Query } from "./index";

/** 19 yoki 19,5 */
export const days = (v: string | number) => String(Number(v)).replace(".", DOT);
/** Ish haqi turi va summa. Soatlik stavka yo'q: hisob kunbay. */
export function PayFields({ mode: init = "daily", daily, monthly, required, hint }: { mode?: string | null; daily?: string | null; monthly?: string | null; required?: boolean; hint?: string }) {
  const [mode, setMode] = useState(init ?? "daily");
  return (
    <>
      <Field label={tx("pay.mode")} name="pay_mode" hint={mode === "daily" ? tx("pay.daily_hint") : tx("pay.monthly_hint")}>{(p) => <select {...p} value={mode} onChange={(e) => setMode(e.target.value)}><option value="daily">{tx("pay.daily")}</option><option value="monthly_by_days">{tx("pay.monthly")}</option></select>}</Field>
      {mode === "daily" ? <Field key="d" label={tx("pay.daily_som")} name="daily_rate" hint={hint}>{(p) => <input {...p} type="number" min={0} step="0.01" inputMode="decimal" required={required} defaultValue={daily ?? ""} />}</Field>
        : <Field key="m" label={tx("pay.monthly_som")} name="monthly_salary" hint={hint}>{(p) => <input {...p} type="number" min={0} step="0.01" inputMode="decimal" required={required} defaultValue={monthly ?? ""} />}</Field>}
    </>
  );
}

export const lineText = (x: PayLine) => (x.mode === "daily" ? `${som(x.rate)} × ${tx("pay.n_days", { 0: days(x.days) })}` : `(${som(x.salary!)} ÷ ${x.norm}) × ${tx("pay.n_days", { 0: days(x.days) })}`);

const STATE: Record<string, [string, string]> = {   // [nom, katak ko'rinishi]
  full: [tx("pay.full"), "bg-green-soft text-green-dark"], half: [tx("pay.half"), "bg-[linear-gradient(135deg,var(--color-green-soft)_50%,transparent_50%)] text-green-dark"], short: [tx("pay.short"), "bg-amber-soft text-amber-dark"],
  pending: [tx("pay.pending"), "border-dashed !border-amber text-amber-dark"], open: [tx("pay.open"), "bg-blue-soft text-link"], absent: [tx("pay.absent"), "bg-orange-soft text-orange-dark"], off: [tx("pay.off"), "text-ink-3"], future: ["", "text-ink-3"],
};
const LEGEND = ["full", "half", "absent", "short", "pending", "open"];
const step = (m: string, n: number) => { const d = new Date(Date.UTC(Number(m.slice(0, 4)), Number(m.slice(5)) - 1 + n, 1)); return d.toISOString().slice(0, 7); };

/** Oylik kalendar va shu oy hisobi: har kun qanday sanalgani va summa qayerdan chiqqani ko'rinib turadi. */
export function MonthPanel({ id }: { id: string }) {
  const now = todayISO().slice(0, 7), [m, setM] = useState(now), [pick, setPick] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["employee", id, "calendar", m], queryFn: () => api.get<MonthCalendar>(`/employees/${id}/calendar?month=${m}`) });
  const nav = "grid size-9 place-items-center rounded-ctl hover:bg-raised disabled:opacity-35";
  return (
    <Panel title={tx("pay.calendar")} action={<div className="flex items-center gap-1"><button type="button" className={nav} aria-label={tx("pay.prev_month")} onClick={() => setM(step(m, -1))}><ChevronLeft size={18} /></button><span className="min-w-28 text-center font-medium" aria-live="polite">{tx("format.months").split(",")[Number(m.slice(5)) - 1]} {m.slice(0, 4)}</span><button type="button" className={nav} aria-label={tx("pay.next_month")} disabled={m >= now} onClick={() => setM(step(m, 1))}><ChevronRight size={18} /></button></div>}>
      <Query q={q} rows={6}>{(d) => {
        const lead = (new Date(d.days[0].date + "T00:00:00Z").getUTCDay() + 6) % 7, sel = d.days.find((x) => x.date === pick), s = d.summary;
        return (
          <div className="grid gap-6 xl:grid-cols-[minmax(300px,1.1fr)_1fr]">
            <div>
              <div className="grid grid-cols-7 gap-1 text-center text-[0.75rem] text-ink-3" aria-hidden="true">{DAYS.map((x) => <span key={x}>{x}</span>)}</div>
              <ul className="mt-1 grid grid-cols-7 gap-1">{d.days.map((x, i) => { const [t0, c] = STATE[x.state], t = x.state === "open" && x.date === todayISO() ? tx("pay.at_work") : t0; return (
                <li key={x.date} style={i === 0 ? { gridColumnStart: lead + 1 } : undefined}><button type="button" data-state={x.state} aria-label={[date(x.date), t, x.late_minutes > 0 && tx("attendance.daq_kech", { 0: x.late_minutes })].filter(Boolean).join(", ")} aria-pressed={pick === x.date} disabled={x.state === "future"} onClick={() => setPick(pick === x.date ? null : x.date)}
                  className={cx("relative grid h-10 w-full place-items-center rounded-ctl border border-transparent text-[0.875rem]", c, pick === x.date && "!border-ink", x.date === todayISO() && "font-bold underline underline-offset-4")}>{i + 1}{x.late_minutes > 0 && <span className="absolute top-1 right-1 size-1.5 rounded-full bg-amber" />}</button></li>); })}</ul>
              <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-[0.8125rem] text-ink-2">{LEGEND.map((k) => <li key={k} className="flex items-center gap-1.5"><span className={cx("size-3.5 rounded-[3px] border border-transparent", STATE[k][1])} />{STATE[k][0]}</li>)}<li className="flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-amber" />{tx("ai_report.kechikish")}</li></ul>
              {sel && <p className="mt-3 rounded-ctl bg-raised px-3 py-2 text-[0.875rem]"><b className="font-medium">{date(sel.date)}.</b> {sel.state === "open" && sel.date === todayISO() ? tx("pay.at_work") : STATE[sel.state][0]}{sel.in && `, ${time(sel.in)} – ${sel.out ? time(sel.out) : "…"}`}{sel.minutes > 0 && `, ${hours(sel.minutes)}`}{sel.late_minutes > 0 && `, ${tx("attendance.daq_kech", { 0: sel.late_minutes })}`}</p>}
            </div>
            <div className="min-w-0 space-y-4">
              <div className="grid grid-cols-3 gap-3">{([[tx("pay.worked"), `${days(s.days_worked)} / ${s.norm_days}`], [tx("common.kelmagan"), d.absent], [tx("ai_report.kechikishlar"), d.late]] as [string, string | number][]).map(([t, v]) => <div key={t}><p className="text-[0.8125rem] text-ink-3">{t}</p><p className="num text-[1.5rem]">{v}</p></div>)}</div>
              {d.pay && (d.pay.missing_rate ? <Notice tone="amber">{tx("employee.stavka_kiritilmagan_bu_xodim_uchun")}</Notice> : <dl className="space-y-1.5 border-t border-line pt-3 text-[0.9375rem]">
                {d.pay.lines.map((x, i) => <Row key={i} t={lineText(x)} v={i === 0 && d.pay!.lines.length === 1 ? som(d.pay!.base) : ""} />)}
                {d.pay.lines.length !== 1 && <Row t={tx("period.asosiy")} v={som(d.pay.base)} />}
                {Number(d.pay.bonus) > 0 && <Row t={tx("period.bonus")} v={`+${som(d.pay.bonus)}`} />}
                {Number(d.pay.deduction) > 0 && <Row t={tx("period.ushlanma")} v={`−${som(d.pay.deduction)}`} />}
                <div className="flex justify-between gap-3 border-t border-line pt-2 font-semibold"><dt>{m === now ? tx("pay.so_far") : tx("common.jami")}</dt><dd className="whitespace-nowrap">{som(d.pay.total)}</dd></div>
              </dl>)}
              {Number(s.pending_days) > 0 && <p className="text-[0.875rem] text-amber-dark">{tx("pay.pending_days", { 0: days(s.pending_days) })}</p>}
              <p className="text-[0.8125rem] text-ink-3">{tx("pay.rule", { 0: hours(d.full_day_minutes), 1: hours(d.half_day_minutes) })}</p>
            </div>
          </div>);
      }}</Query>
    </Panel>
  );
}
const Row = ({ t, v }: { t: string; v: string }) => <div className="flex justify-between gap-3"><dt className="text-ink-2">{t}</dt><dd className="whitespace-nowrap">{v}</dd></div>;

export const Converted = () => <Badge tone="amber">{tx("pay.check")}</Badge>;
