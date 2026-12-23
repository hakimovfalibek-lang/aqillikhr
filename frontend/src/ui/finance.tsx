import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { date, dateTime, group, monthName, monthShort, short, signed, som, todayISO, when } from "../lib/format";
import { useFilters } from "../lib/hooks";
import { DOC_TYPE, EXPENSE, FIN_ORIGIN, FIN_STATUS, INCOME, UNIT_KIND } from "../lib/labels";
import type { FinEntry, FinEntryFull, FinOverview, FinUnit } from "../lib/types";
import { Badge, Button, cx, DateRange, Dialog, Empty, Facts, Field, Form, Notice, nul, Panel, Query, Tbl, useAct, useRefresh, useUI } from "./index";
import { ModeTag } from "./vision";

export const FIN = ["finance", "dashboard", "alerts", "impact"];
export const useUnits = (enabled = true) => useQuery({ queryKey: ["finance", "units"], queryFn: () => api.get<FinUnit[]>("/finance/units"), staleTime: 60_000, enabled });

// ---------- Davr va bo'linma filtri ----------
const iso = (y: number, m: number, d: number) => new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10);
export const PERIODS: [string, string][] = [["12", tx("finance.songgi_12_oy")], ["oy", tx("finance.shu_oy")], ["otgan-oy", tx("finance.otgan_oy")], ["chorak", tx("finance.shu_chorak")], ["otgan-chorak", tx("finance.otgan_chorak")], ["yil", tx("finance.shu_yil")], ["otgan-yil", tx("finance.otgan_yil")], ["oraliq", tx("finance.boshqa_oraliq")]];
export function periodRange(k: string, from = "", to = ""): { date_from: string; date_to: string } {
  const t = todayISO(), y = Number(t.slice(0, 4)), m = Number(t.slice(5, 7)) - 1, q = Math.floor(m / 3) * 3;
  const x: Record<string, [string, string]> = { "12": [iso(y, m - 11, 1), t], oy: [iso(y, m, 1), t], "otgan-oy": [iso(y, m - 1, 1), iso(y, m, 0)], chorak: [iso(y, q, 1), t], "otgan-chorak": [iso(y, q - 3, 1), iso(y, q, 0)], yil: [iso(y, 0, 1), t], "otgan-yil": [iso(y - 1, 0, 1), iso(y - 1, 11, 31)] };
  if (k.length === 7) return { date_from: k + "-01", date_to: [iso(Number(k.slice(0, 4)), Number(k.slice(5)), 0), t].sort()[0] };
  const [a, b] = x[k] ?? [from || iso(y, m - 11, 1), to || t];
  return { date_from: a, date_to: b };
}
export function useFin() {
  const f = useFilters(), key = f.get("davr") || "12";
  return { f, key, unit: f.get("bolinma"), range: periodRange(key, f.get("date_from"), f.get("date_to")) };
}
export function FinFilters({ units = true, children }: { units?: boolean; children?: React.ReactNode }) {
  const { f, key, range } = useFin(), us = useUnits(units);
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label={tx("finance.filtr")}>
      <select className="ctl !w-auto" aria-label={tx("common.davr")} value={key} onChange={(e) => f.set({ davr: e.target.value === "12" ? null : e.target.value, date_from: null, date_to: null })}>{PERIODS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}{key.length === 7 && <option value={key}>{monthName(key)}</option>}</select>
      {key === "oraliq" && <div className="w-full max-w-[440px]"><DateRange from={range.date_from} to={range.date_to} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} /></div>}
      {units && <UnitSelect className="!w-auto max-w-full" units={us.data ?? []} value={f.get("bolinma")} onChange={(v) => f.set({ bolinma: v || null })} all />}
      {children}
      <span className="text-[0.875rem] text-ink-3">{date(range.date_from)} – {date(range.date_to)}</span>
    </div>
  );
}
export function UnitSelect({ units, value, onChange, all, className, ...p }: { units: FinUnit[]; value?: string; onChange?: (v: string) => void; all?: boolean; className?: string; id?: string; name?: string }) {
  const opts = (k: string) => units.filter((u) => u.kind === k && (all || u.is_active)).map((u) => <option key={u.id} value={u.id}>{u.name}</option>);
  return (
    <select {...p} className={cx("ctl", className)} aria-label={p.id ? undefined : tx("common.bolinma")} {...(onChange ? { value, onChange: (e) => onChange(e.target.value) } : { defaultValue: value })}>
      <option value="">{all ? tx("common.butun_tashkilot") : tx("finance.taqsimlanmagan_umumiy")}</option>
      <optgroup label={tx("finance.sexlar")}>{all && <option value="workshop">{tx("finance.barcha_sexlar")}</option>}{opts("workshop")}</optgroup><optgroup label={tx("common.omborlar")}>{all && <option value="warehouse">{tx("common.barcha_omborlar")}</option>}{opts("warehouse")}</optgroup>
      {all && <option value="none">{tx("common.taqsimlanmagan")}</option>}
    </select>
  );
}

// ---------- Kichik bo'laklar ----------
/** O'zgarish foizi. Xarajat o'sishi yaxshi emas, shuning uchun rang ma'noga qarab. */
export function Delta({ now, before, up = "good" }: { now: string; before: string; up?: "good" | "bad" }) {
  const a = Number(now), b = Number(before);
  if (!b) return null;
  const p = ((a - b) / Math.abs(b)) * 100, good = p === 0 ? null : p > 0 === (up === "good");
  return <span title={tx("finance.oldingi_davrda_som", { 0: signed(before) })} className={cx("text-[0.875rem] whitespace-nowrap", good === null ? "text-ink-3" : good ? "text-green-dark" : "text-orange-dark")}>{p > 0 ? "▲" : p < 0 ? "▼" : ""} {Math.abs(p).toFixed(Math.abs(p) < 10 ? 1 : 0).replace(".", ",")}%</span>;
}
export const Net = ({ v, className }: { v: string; className?: string }) => <span className={cx("whitespace-nowrap", Number(v) < 0 ? "text-orange-dark" : "text-green-dark", className)}>{signed(v)}</span>;
export const DemoNote = () => <p className="mt-4 flex items-start gap-2 text-[0.875rem] text-ink-3"><ModeTag mode="demo" /><span>{tx("finance.natija_tasdiqlangan_daromad_tasdiqlangan_xarajat")}</span></p>;

// ---------- Oylik grafik ----------
export function MonthBars({ data, onPick, picked }: { data: FinOverview["months"]; onPick: (month: string) => void; picked: string }) {
  const [hot, setHot] = useState<number | null>(null), [table, setTable] = useState(false), H = 210;
  const hi = Math.max(1, ...data.flatMap((d) => [Number(d.revenue), Number(d.expenses)])), lo = Math.min(0, ...data.map((d) => Number(d.net)));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * 10 ** Math.floor(Math.log10((hi - lo) / 4))).find((k) => (hi - lo) / k <= 5) ?? hi, top = Math.ceil(hi / step) * step, bot = Math.floor(lo / step) * step, Y = (v: number) => ((top - v) / (top - bot)) * H;
  const h = data[hot ?? data.length - 1], ticks = Array.from({ length: Math.round((top - bot) / step) + 1 }, (_, i) => bot + i * step);
  const key = (c: string, t: string, v: string) => <span className="inline-flex items-center gap-1.5"><i className={cx("size-2.5 rounded-[2px]", c)} />{t} <b className="font-medium text-ink">{short(v)}</b></span>;
  return (
    <Panel title={tx("finance.oylar_boyicha")} action={<Button small v="ghost" onClick={() => setTable(!table)}>{table ? tx("common.grafik") : tx("common.jadval")}</Button>}>
      {table ? <div className="max-h-[290px] overflow-auto"><Tbl><thead><tr><th>{tx("common.oy")}</th><th className="r">{tx("common.daromad")}</th><th className="r">{tx("finance.xarajat")}</th><th className="r">{tx("common.natija")}</th></tr></thead><tbody>{data.map((d) => <tr key={d.month}><td>{monthName(d.month)}</td><td className="r">{group(d.revenue)}</td><td className="r">{group(d.expenses)}</td><td className="r"><Net v={d.net} /></td></tr>)}</tbody></Tbl></div> : <>
        <div className="mb-3 flex min-h-6 flex-wrap items-center gap-x-5 gap-y-1 text-[0.875rem] text-ink-2" aria-live="polite"><b className="min-w-28 font-medium text-ink">{monthName(h.month)}</b>{key("bg-revenue", tx("common.daromad"), h.revenue)}{key("bg-expense", tx("finance.xarajat"), h.expenses)}{key("!h-0.5 !w-4 bg-ink", tx("common.natija"), h.net)}</div>
        <div className="relative pl-14" style={{ height: H + 24 }} onMouseLeave={() => setHot(null)}>
          {ticks.map((v) => <div key={v} className={cx("absolute right-0 left-14 border-t", v === 0 ? "border-line-2" : "border-line")} style={{ top: Y(v) }}><span className="absolute -top-2.5 -left-14 w-12 text-right text-[0.75rem] text-ink-3">{v ? short(v).replace("\u00a0", " ") : "0"}</span></div>)}
          <div className="absolute inset-y-0 right-0 left-14 flex">
            {data.map((d, i) => (
              <button key={d.month} type="button" aria-pressed={picked === d.month.slice(0, 7)} aria-label={tx("finance.daromad_xarajat_natija_shu_oyni", { 0: monthName(d.month), 1: short(d.revenue), 2: short(d.expenses), 3: short(d.net) })} onFocus={() => setHot(i)} onMouseEnter={() => setHot(i)} onClick={() => onPick(d.month.slice(0, 7))} className={cx("relative h-full min-w-0 flex-1", hot === i && "bg-raised", !d.in_range && "opacity-45")}>
                <span className="absolute inset-x-0 mx-auto flex w-[70%] max-w-10 items-end justify-center gap-0.5" style={{ bottom: 24 + (H - Y(0)), height: Y(0) }}>
                  <span className="flex-1 rounded-t-[3px] bg-revenue" style={{ height: Math.max(Number(d.revenue) ? 2 : 0, Y(0) - Y(Number(d.revenue))) }} /><span className="flex-1 rounded-t-[3px] bg-expense" style={{ height: Math.max(Number(d.expenses) ? 2 : 0, Y(0) - Y(Number(d.expenses))) }} />
                </span>
                <span className={cx("absolute bottom-0 left-1/2 -translate-x-1/2 text-[0.75rem]", picked === d.month.slice(0, 7) ? "font-medium text-ink" : "text-ink-3", data.length > 14 && i % 2 === 1 && "hidden", i % 2 === 1 && "max-sm:hidden")}>{monthShort(d.month)}</span>
              </button>))}
          </div>
          <svg className="pointer-events-none absolute top-0 right-0 left-14 overflow-visible" style={{ width: "calc(100% - 56px)", height: H }} viewBox={`0 0 ${data.length} ${H}`} preserveAspectRatio="none" aria-hidden="true"><polyline points={data.map((d, i) => `${i + 0.5},${Y(Number(d.net))}`).join(" ")} fill="none" stroke="var(--color-ink)" strokeWidth="2" vectorEffect="non-scaling-stroke" /></svg>
          {data.map((d, i) => <span key={d.month} className="pointer-events-none absolute size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ink ring-2 ring-panel" style={{ top: Y(Number(d.net)), left: `calc(56px + (100% - 56px) * ${(i + 0.5) / data.length})` }} />)}
        </div></>}
    </Panel>
  );
}

/** Turkum yoki bo'linma ulushi: bitta rang, uzunlik = summa, raqam yonida. */
export function Bars({ rows, color }: { rows: { key: string; label: React.ReactNode; amount: string; to?: string; sub?: string }[]; color: string }) {
  const max = Math.max(1, ...rows.map((r) => Number(r.amount))), sum = rows.reduce((a, r) => a + Number(r.amount), 0);
  return <ul className="space-y-2.5">{rows.map((r) => { const b = <><span className="flex items-baseline justify-between gap-3"><span className="min-w-0 truncate">{r.label}</span><span className="shrink-0 text-[0.875rem] tabular-nums" title={som(r.amount)}>{short(r.amount)} <span className="inline-block w-9 text-right text-ink-3">{((Number(r.amount) / sum) * 100).toFixed(0)}%</span></span></span><span className="mt-1 block h-1.5 rounded-[2px] bg-raised"><span className="block h-full rounded-[2px]" style={{ width: `${Math.max(0.6, (Number(r.amount) / max) * 100)}%`, background: color }} /></span></>; return <li key={r.key}>{r.to ? <Link to={r.to} className="block hover:brightness-125">{b}</Link> : b}</li>; })}</ul>;
}
/** Musbat va manfiy natija bitta nol chizig'i atrofida: foyda o'ngga, zarar chapga. */
export function NetBars({ rows }: { rows: { key: string; label: string; sub: string; net: string; before?: string; to?: string }[] }) {
  const xs = rows.flatMap((r) => [Number(r.net), Number(r.before ?? 0)]), hi = Math.max(0, ...xs), lo = Math.min(0, ...xs), span = hi - lo || 1, zero = (-lo / span) * 100;
  const bar = (v: number, cls: string) => <span className={cx("absolute", v < 0 ? "rounded-l-[3px]" : "rounded-r-[3px]", cls)} style={v < 0 ? { right: `${100 - zero}%`, width: `${(-v / span) * 100}%` } : { left: `${zero}%`, width: `${(v / span) * 100}%` }} />;
  return <ul className="divide-y divide-line">{rows.map((r) => { const n = Number(r.net), b = <><span className="min-w-0 max-sm:flex-1 sm:w-48"><span className="block truncate font-medium">{r.label}</span><span className="block text-[0.8125rem] text-ink-3">{r.sub}</span></span>
    <span className="relative h-7 min-w-24 flex-1 max-sm:order-3 max-sm:basis-full" aria-hidden="true"><span className="absolute inset-y-0 w-px bg-line-2" style={{ left: `${zero}%` }} />{bar(n, cx("top-1.5 h-4", n < 0 ? "bg-expense" : "bg-revenue"))}{r.before !== undefined && <span className="absolute inset-y-0.5 w-0.5 bg-ink" title={tx("common.oldingi_davr")} style={{ left: `${((Number(r.before) - lo) / span) * 100}%` }} />}</span>
    <span className="w-28 shrink-0 text-right" title={som(r.net)}><span className={n < 0 ? "text-orange-dark" : "text-green-dark"}>{short(r.net)}</span></span></>; const c = "flex items-center gap-x-4 gap-y-1 px-4 py-2.5 max-sm:flex-wrap"; return <li key={r.key}>{r.to ? <Link to={r.to} className={cx(c, "hover:bg-raised")}>{b}</Link> : <div className={c}>{b}</div>}</li>; })}</ul>;
}

export const unitNames = (e: FinEntry) => (e.units.length > 1 ? tx("finance.ta_bolinma", { 0: e.units.length }) : e.units[0]?.name ?? tx("common.taqsimlanmagan"));

// ---------- Yozuv oynasi ----------
const ACT: Record<string, { label: string; v: "primary" | "secondary" | "danger"; ok: string }> = {
  approve: { label: tx("common.tasdiqlash"), v: "primary", ok: tx("finance.yozuv_tasdiqlandi_hisobga_kirdi") }, submit: { label: tx("finance.tasdiqqa_yuborish"), v: "primary", ok: tx("finance.tasdiqqa_yuborildi") }, reject: { label: tx("common.rad_etish"), v: "secondary", ok: tx("common.yozuv_rad_etildi") },
  withdraw: { label: tx("finance.qoralamaga_qaytarish"), v: "secondary", ok: tx("finance.qoralamaga_qaytarildi") }, reverse: { label: tx("finance.storno_qilish"), v: "danger", ok: tx("finance.yozuv_storno_qilindi_hisobdan_chiqdi") },
};
const HIST: Record<string, string> = { create: tx("finance.yaratildi"), update: tx("finance.tahrirlandi"), submit: tx("finance.tasdiqqa_yuborildi"), withdraw: tx("finance.qoralamaga_qaytarildi"), approve: tx("finance.tasdiqlandi"), reject: tx("finance.rad_etildi"), reverse: tx("finance.storno_qilindi"), propose: tx("finance.hodisa_boyicha_taklif_yuborildi"), payroll: tx("finance.ish_haqi_davridan_yozildi") };
export function EntryDialog({ id, onClose, onEdit }: { id: string; onClose: () => void; onEdit: (e: FinEntryFull) => void }) {
  const q = useQuery({ queryKey: ["finance", "entry", id], queryFn: () => api.get<FinEntryFull>(`/finance/entries/${id}`) }), { ask } = useUI(), [note, setNote] = useState("");
  const act = useAct((action: string) => api.post<FinEntryFull>(`/finance/entries/${id}/action`, { action, note: nul(note), version: q.data!.version }), { ok: (e) => ACT[{ approved: "approve", pending: "submit", rejected: "reject", draft: "withdraw", reversed: "reverse" }[e.status]!].ok, keys: FIN, done: () => setNote("") });
  const del = useAct(() => api.del(`/finance/entries/${id}`), { ok: tx("finance.qoralama_ochirildi"), keys: FIN, done: onClose });
  return (
    <Dialog wide title={q.data ? `${q.data.code} ${q.data.kind === "income" ? tx("finance_2.income_word") : tx("finance_2.expense_word")}` : tx("common.yozuv")} onClose={onClose}>
      <Query q={q}>{(e) => { const b = e.basis, needs = e.actions.some((a) => a === "reject" || a === "reverse"); return (
        <div className="grid gap-6 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <div className="min-w-0 space-y-5">
            <div><p className={cx("num text-[2.25rem]", e.kind === "income" ? "text-green-dark" : "text-ink")}>{group(e.amount)} <span className="text-[1rem] text-ink-3">{tx("common.som")}</span></p><p className="mt-1">{e.description}</p><p className="mt-2 flex flex-wrap gap-2"><Badge of={FIN_STATUS} k={e.status} /><Badge>{e.category_label}</Badge>{e.status !== "approved" && <span className="text-[0.875rem] text-ink-3">{tx("finance.hisobga_kirmaydi")}</span>}</p></div>
            {b.event && <section className="rounded-ctl border border-line p-3.5"><h3 className="mb-2 font-medium">{tx("finance.asos_kamera_hodisasi")}</h3><Facts items={[[tx("common.hodisa"), e.can_open_event ? <Link className="link" to={`/hodisalar/${b.event.id}`}>№{b.event.number} {b.event.title}</Link> : `№${b.event.number} ${b.event.title}`], [tx("common.vaqti"), dateTime(b.event.at)], [tx("common.joy"), b.event.place], [tx("finance.menejer_xulosasi"), b.conclusion], [tx("finance.taklif_izohi"), b.note], [tx("common.hujjat"), b.document ? `${DOC_TYPE[b.document.doc_type]} №${b.document.number}` : tx("common.yoq_2")], [tx("common.hisob"), tx("finance.som_2", { 0: b.quantity, 1: group(b.unit_value), 2: b.source === "document" ? tx("finance.qiymat_hujjatdan") : tx("finance.qiymat_qolda_kiritilgan") })], [tx("finance.yubordi"), b.proposed_by]]} /></section>}
            {b.payroll && <Notice tone="gray">{rich("finance.bu_yozuv_davri_yakunlanganda_avtomatik", { 0: <Link className="link" to={`/ish-haqi/${b.payroll.id}`}>{b.payroll.name}</Link> })}</Notice>}
            {e.actions.length > 0 && <div className="border-t border-line pt-4">{needs && <Field label={e.actions.includes("reverse") ? tx("finance.storno_sababi") : tx("common.izoh")} name="note" hint={e.actions.includes("reverse") ? tx("finance.yozuv_ochmaydi_tarixda_qoladi_hisobdan") : tx("finance.rad_etilsa_sababi_majburiy")}>{(p) => <textarea {...p} rows={2} maxLength={500} value={note} onChange={(x) => setNote(x.target.value)} />}</Field>}
              <div className="mt-3 flex flex-wrap gap-2">{["approve", "submit", "reject", "withdraw", "reverse"].filter((a) => e.actions.includes(a)).map((a) => <Button key={a} v={ACT[a].v} busy={act.isPending && act.variables === a} disabled={act.isPending || ((a === "reject" || a === "reverse") && !note.trim())} onClick={() => act.mutate(a)}>{ACT[a].label}</Button>)}
                {e.editable && <Button onClick={() => onEdit(e)}>{tx("common.tahrirlash")}</Button>}{e.editable && <Button v="ghost" busy={del.isPending} onClick={async () => (await ask({ title: tx("finance.qoralamani_ochirish"), text: tx("finance.ochiriladi_bu_amal_auditga_yoziladi", { 0: e.code }), ok: tx("common.ochirish"), danger: true })) && del.mutate()}>{tx("common.ochirish")}</Button>}</div></div>}
          </div>
          <div className="min-w-0 space-y-5">
            <Facts items={[[tx("common.sana"), date(e.entry_date)], [tx("common.manba"), FIN_ORIGIN[e.origin]], [tx("finance.kiritildi"), `${e.created_by ?? tx("common.tizim")}, ${dateTime(e.created_at)}`], ...(e.decided_at ? [[tx("event.qaror"), `${e.decided_by ?? tx("common.tizim")}, ${dateTime(e.decided_at)}`]] as [string, string][] : []), ...(e.decision_note ? [[tx("finance.qaror_izohi"), e.decision_note]] as [string, string][] : [])]} />
            <div><h3 className="mb-2 font-medium">{tx("common.bolinmalar")}</h3><ul className="space-y-1.5">{e.units.map((u) => <li key={u.id ?? "x"} className="flex justify-between gap-3"><span>{u.name ?? tx("common.taqsimlanmagan")}{u.kind && <span className="text-ink-3">, {UNIT_KIND[u.kind].toLowerCase()}</span>}</span><span className="tabular-nums">{group(u.amount)}</span></li>)}</ul></div>
            <div><h3 className="mb-2 font-medium">{tx("common.tarix")}</h3>{e.history.length === 0 ? <p className="text-ink-3">{tx("finance.boshlangich_namuna_yozuvi")}</p> : <ol className="space-y-2.5 border-l border-line pl-3.5">{e.history.slice().reverse().map((h, i) => <li key={i}><p>{HIST[h.action] ?? h.action}</p>{h.note && <p className="text-[0.875rem] text-ink-2">{h.note}</p>}<p className="text-[0.8125rem] text-ink-3">{h.actor}, {when(h.at)}</p></li>)}</ol>}</div>
          </div>
        </div>); }}</Query>
    </Dialog>
  );
}

export function EntryForm({ kind, entry, onClose }: { kind: "income" | "expense"; entry?: FinEntryFull; onClose: () => void }) {
  const units = useUnits(), refresh = useRefresh(), { toast } = useUI(), cats = kind === "income" ? INCOME : EXPENSE;
  return (
    <Dialog title={entry ? tx("finance.ni_tahrirlash", { 0: entry.code }) : kind === "income" ? tx("finance.namuna_daromad_qoshish") : tx("finance.namuna_xarajat_qoshish")} onClose={onClose}>
      {units.data && <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (v) => {
        const b = { kind, category: v.category, unit_id: nul(v.unit_id), amount: v.amount.replace(/[\s\u00a0]/g, "").replace(",", "."), entry_date: v.entry_date, description: v.description };
        const r = await (entry ? api.put<FinEntryFull>(`/finance/entries/${entry.id}`, b) : api.post<FinEntryFull>("/finance/entries", { ...b, action: v.action }));
        refresh(...FIN); toast(r.status === "approved" ? tx("finance.tasdiqlandi_hisobga_kirdi", { 0: r.code }) : r.status === "pending" ? tx("finance.tasdiq_kutmoqda_hisobga_hali_kirmadi", { 0: r.code }) : tx("finance.qoralama_sifatida_saqlandi", { 0: r.code })); onClose();
      }}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={tx("common.turkum")} name="category">{(p) => <select {...p} required defaultValue={entry?.category ?? ""}><option value="" disabled>{tx("common.tanlang")}</option>{Object.entries(cats).filter(([k]) => k !== "payroll" && k !== "inventory_loss").map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</Field>
          <Field label={tx("common.bolinma")} name="unit_id" hint={tx("finance.faqat_togridan_togri_tegishlisini_tanlang")}>{(p) => <UnitSelect {...p} units={units.data!} value={entry?.units[0]?.id ?? ""} />}</Field>
          <Field label={tx("common.summa_som")} name="amount">{(p) => <input {...p} required inputMode="decimal" autoComplete="off" placeholder="12 500 000" defaultValue={entry ? String(Number(entry.amount)) : ""} />}</Field>
          <Field label={tx("common.sana")} name="entry_date">{(p) => <input {...p} type="date" required max={todayISO()} defaultValue={entry?.entry_date ?? todayISO()} />}</Field>
        </div>
        <Field label={tx("common.izoh")} name="description">{(p) => <input {...p} required minLength={3} maxLength={300} defaultValue={entry?.description} />}</Field>
        {!entry && <Field label={tx("finance.keyin")} name="action">{(p) => <select {...p} defaultValue="submit"><option value="draft">{tx("finance.qoralama_bolib_tursin")}</option><option value="submit">{tx("finance.tasdiqqa_yuborilsin")}</option><option value="approve">{tx("finance.darhol_tasdiqlansin")}</option></select>}</Field>}
        {kind === "expense" && <Notice tone="gray">{tx("finance.ish_haqi_bu_yerda_kiritilmaydi")}</Notice>}
      </Form>}
    </Dialog>
  );
}
export const EmptyFin = () => <Empty title={tx("finance.bu_davrda_tasdiqlangan_yozuv_yoq")}>{tx("finance.boshqa_davr_yoki_bolinmani_tanlang")}</Empty>;
