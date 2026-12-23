import { rich, tx } from "../lib/i18n";
import { CalendarCheck, CalendarDays, CalendarRange, Siren, TrendingUp, Users, Warehouse, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { REP_DELIVERY } from "../lib/labels";
import type { RepCard, RepChange, RepEvidence, RepMetric } from "../lib/types";
import { Badge, Button, cx, Tbl } from "./index";

export const REP = ["ai-reports", "alerts"];
export const KIND_ICON: Record<string, LucideIcon> = { daily: CalendarCheck, weekly: CalendarRange, monthly: CalendarDays, critical: Siren, financial: TrendingUp, warehouse: Warehouse, workforce: Users };

/** Ro'yxatdagi Telegram holati: nechta odamga yetdi. To'liq kanallar jadvali hisobot sahifasida. */
export function TgMark({ c }: { c: RepCard["channels"] }) {
  const s = c.telegram ?? {}, sent = Object.entries(s).filter(([k]) => k !== "not_linked"), total = sent.reduce((a, [, n]) => a + n, 0);
  if (!total) return <span className="text-ink-3">{s.not_linked ? tx("common.ulanmagan") : "—"}</span>;
  const k = ["failed", "queued", "simulated", "delivered", "cancelled"].find((x) => s[x])!;
  return <span className="inline-flex flex-col items-start gap-1"><Badge of={REP_DELIVERY} k={k} />{k !== "simulated" && <span className="text-[0.8125rem] text-ink-3">{s.delivered ?? 0} {rich("report.kishiga_yetdi", { 0: total })}</span>}</span>;
}

/** O'zgarish: belgi yo'nalishni, rang esa yaxshi-yomonni bildiradi. */
export function Change({ c, before }: { c: RepChange | null; before?: string | null }) {
  if (!c) return null;
  if (c.direction === "same") return <span className="text-ink-3">{tx("report.ozgarmagan")}</span>;
  return <span className={c.good === null ? "text-ink-2" : c.good ? "text-green-dark" : "text-orange-dark"}><span className="whitespace-nowrap">{c.direction === "up" ? "▲" : "▼"} {c.abs_text}</span>{before && <span className="text-ink-3">{rich("report.oldin", { 0: before })}</span>}</span>;
}
export function Metrics({ items }: { items: RepMetric[] }) {
  return (
    <dl className="grid grid-cols-2 overflow-hidden rounded-ctl border border-line sm:grid-cols-3 lg:grid-cols-4">
      {items.map((m) => <div key={m.key} className="-mr-px -mb-px min-w-0 border-r border-b border-line px-3.5 py-3"><dt className="text-[0.8125rem] text-ink-2">{m.label}</dt><dd className={cx("num mt-1 break-words", m.text.length > 11 ? "text-[1.375rem]" : "text-[1.75rem]")}>{m.text}</dd><dd className="mt-1 text-[0.8125rem]">{m.change ? <Change c={m.change} before={m.change.direction === "same" ? null : m.previous_text} /> : <span className="text-ink-3">{m.state ? tx("report.hozirgi_holat") : tx("common.taqqoslanmagan")}</span>}</dd></div>)}
    </dl>
  );
}

/** Kunlar yoki soatlar bo'yicha ustunlar. Bitta ko'rsatkich, bitta rang; tanlagich qaysi ko'rsatkichni almashtiradi. */
export function DayBars({ x, sets, hourly }: { x: string[]; sets: { key: string; label: string; v: number[]; color: string }[]; hourly: boolean }) {
  const [k, setK] = useState(sets[0].key), [hot, setHot] = useState<number | null>(null), [table, setTable] = useState(false), s = sets.find((i) => i.key === k) ?? sets[0], H = 130;
  const max = Math.max(...s.v), top = max <= 4 ? 4 : Math.ceil(max / 5) * 5, sum = s.v.reduce((a, b) => a + b, 0), every = Math.ceil(x.length / 12), name = (i: number) => (hourly ? `${x[i]}:00` : x[i]);
  return (
    <figure>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {sets.length > 1 ? <div role="group" aria-label={tx("report.grafik_korsatkichi")} className="flex flex-wrap gap-1">{sets.map((i) => <button key={i.key} type="button" aria-pressed={i.key === s.key} onClick={() => setK(i.key)} className={cx("min-h-8 rounded-ctl px-2.5 text-[0.875rem]", i.key === s.key ? "bg-raised font-medium text-ink" : "text-ink-3 hover:text-ink")}>{i.label}</button>)}</div> : <span className="font-medium">{s.label}</span>}
        <span className="ml-auto text-[0.875rem] text-ink-2" aria-live="polite">{hot !== null ? <><b className="text-ink">{name(hot)}</b>: {s.v[hot]}</> : <>{rich("report.jami", { 0: sum })}</>}</span>
        <Button small v="ghost" onClick={() => setTable(!table)}>{table ? tx("common.grafik") : tx("common.jadval")}</Button>
      </div>
      {table ? <div className="max-h-[220px] overflow-auto"><Tbl><thead><tr><th>{hourly ? tx("common.soat") : tx("common.kun")}</th>{sets.map((i) => <th key={i.key} className="r">{i.label}</th>)}</tr></thead><tbody>{x.map((d, n) => <tr key={d}><td>{name(n)}</td>{sets.map((i) => <td key={i.key} className="r">{i.v[n]}</td>)}</tr>)}</tbody></Tbl></div> : (
        <div className="relative pl-7" style={{ height: H + 22 }} onMouseLeave={() => setHot(null)} role="img" aria-label={tx("report.jami_batafsil_jadval_tugmasi", { 0: s.label, 1: sum })}>
          {[0, 0.5, 1].map((f) => <div key={f} className="absolute right-0 left-7 border-t border-line" style={{ top: H - f * H }}><span className="absolute -top-2.5 -left-7 w-5 text-right text-[0.75rem] text-ink-3">{f * top}</span></div>)}
          <div className="absolute inset-y-0 right-0 left-7 flex">{x.map((d, i) => (
            <div key={d} className={cx("relative flex-1", hot === i && "bg-raised")} onMouseEnter={() => setHot(i)} onClick={() => setHot(i)}>
              {s.v[i] > 0 && <span className="absolute inset-x-0 mx-auto w-[62%] max-w-7 rounded-t-[3px]" style={{ bottom: 22, height: Math.max(3, (s.v[i] / top) * H), background: s.color }} />}
              {i % every === 0 && <span className={cx("absolute bottom-0 left-1/2 -translate-x-1/2 text-[0.75rem] whitespace-nowrap text-ink-3", (i / every) % 2 === 1 && "max-sm:hidden")}>{d}</span>}
            </div>))}
          </div>
        </div>
      )}
    </figure>
  );
}

/** 16.7: har kuzatuvning dalili. Raqam, oldingi qiymat, farq, davr va manba hodisalar. */
export function Evidence({ e, refs = true }: { e: RepEvidence; refs?: boolean }) {
  return (
    <p className="mt-1 text-[0.8125rem] text-ink-3">
      {e.label}: <b className="font-medium text-ink-2">{e.current}</b>{e.previous !== null && <>{rich("report.oldin_farq", { 0: e.previous, 1: e.diff })}{e.pct && ` (${e.pct})`}</>}. {e.period}{e.previous_period && ` / ${e.previous_period}`}.
      {refs && e.refs.length > 0 && <> {tx("report.manba")} {e.refs.map((r, i) => <span key={r.id}>{i > 0 && ", "}<Link className="link" to={`/hodisalar/${r.id}`}>{r.label}</Link></span>)}.</>}
      {e.link && <> <Link className="link" to={e.link}>{tx("report.yozuvlar")}</Link></>}
    </p>
  );
}
