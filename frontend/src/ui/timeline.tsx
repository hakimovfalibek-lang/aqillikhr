import { rich, tx } from "../lib/i18n";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { hourOf, time, timeS } from "../lib/format";
import type { Dashboard, TimelineItem } from "../lib/types";
import { cx } from "./index";
import { ModeTag } from "./vision";

const LANES: [string, string[], string][] = [
  [tx("common.zona_buzilishi"), ["zone_breach"], "bg-orange text-white"], [tx("common.transport_2"), ["vehicle_detected"], "bg-vehicle text-midnight"], [tx("common.odam_2"), ["person_appeared"], "bg-person text-midnight"],
  [tx("timeline.himoya_va_yiqilish"), ["ppe_violation", "fall_detected"], "bg-amber text-midnight"], [tx("timeline.tovar_va_kamera"), ["goods_movement", "camera_error", "other"], "bg-blue text-white"],
  [tx("common.davomat"), ["check_in", "check_out"], "bg-green text-midnight"], [tx("common.menejer_qarori"), ["decision"], "bg-ink-3 text-surface"],
];
const pct = (h: number) => `${(h / 24) * 100}%`, hh = (t: string) => Number(t.slice(0, 2)) + Number(t.slice(3, 5)) / 60, STEP = 0.5;

/** 24 soatlik tasma. Yarim soat ichidagi yozuvlar bitta belgiga yig'iladi, tanlansa ro'yxati ochiladi. */
export function Timeline({ items, day }: { items: TimelineItem[]; day?: Dashboard["day"] }) {
  const [now, setNow] = useState(Date.now()), [sel, setSel] = useState<string | null>(null);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);
  // Tor ekranda tasma hozirgi soatdan boshlansin
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { const b = box.current; if (b) b.scrollLeft = (hourOf(Date.now()) / 24) * (b.scrollWidth - 144) + 144 - b.clientWidth * 0.75; }, []);
  const lanes = useMemo(() => LANES.map(([name, kinds, tone]) => {
    const b = new Map<number, TimelineItem[]>();
    items.filter((x) => kinds.includes(x.kind)).forEach((x) => { const k = Math.floor(hourOf(x.at) / STEP); b.set(k, [...(b.get(k) ?? []), x]); });
    return { name, tone, buckets: [...b.entries()].sort((a, c) => a[0] - c[0]) };
  }), [items]);
  const work = day?.warehouses.filter((w) => w.open_today) ?? [], from = Math.min(...work.map((w) => hh(w.work_start))), to = Math.max(...work.map((w) => hh(w.work_end)));
  const [ln, bk] = sel?.split("|") ?? [], open = lanes.find((l) => l.name === ln)?.buckets.find(([k]) => String(k) === bk)?.[1];
  return (
    <section aria-label={tx("timeline.bugungi_tasma")} className="rounded-panel border border-line bg-panel">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 pt-3.5"><h2>{tx("timeline.bugungi_24_soat")}</h2><p className="text-[0.8125rem] text-ink-3">{rich("timeline.ta_yozuv_belgini_tanlasangiz_tafsiloti", { 0: items.length })}</p></div>
      <div ref={box} className="overflow-x-auto px-4 pt-3 pb-3"><div className="min-w-[680px]">
        {lanes.map((l) => (
          <div key={l.name} className="flex items-center border-t border-line first:border-t-0">
            <span className="w-36 shrink-0 pr-3 text-[0.8125rem] text-ink-2">{l.name}</span>
            <div className="relative h-8 flex-1">
              {work.length > 0 && to > from && <span className="absolute inset-y-0 bg-blue/10" style={{ left: pct(from), width: pct(to - from) }} />}
              {l.buckets.map(([k, xs]) => { const id = `${l.name}|${k}`, crit = xs.some((x) => x.severity === "critical"); return (
                <button key={k} type="button" aria-pressed={sel === id} aria-label={tx("timeline.ta", { 0: l.name, 1: time(xs[0].at), 2: xs.length })} title={`${time(xs[0].at)}: ${xs[0].title}${xs.length > 1 ? tx("timeline.va_yana_ta", { 0: xs.length - 1 }) : ""}`} onClick={() => setSel(sel === id ? null : id)} style={{ left: pct((k + 0.5) * STEP) }}
                  className={cx("absolute top-1/2 grid h-5 min-w-3 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-[3px] px-[3px] text-[0.6875rem] leading-none font-bold", l.tone, crit && l.name !== "Zona buzilishi" && "ring-2 ring-orange", sel === id && "outline-2 outline-offset-1 outline-white")}>{xs.length > 1 ? xs.length : ""}</button>); })}
              <span className="pointer-events-none absolute inset-y-0 w-px bg-ink" style={{ left: pct(hourOf(now)) }} />
            </div>
          </div>))}
        <div className="flex"><span className="w-36 shrink-0" /><div className="relative mt-1 h-5 flex-1 text-[0.75rem] text-ink-3">{[0, 3, 6, 9, 12, 15, 18, 21, 24].map((h) => <span key={h} className={cx("absolute", h === 0 ? "" : h === 24 ? "-translate-x-full" : "-translate-x-1/2")} style={{ left: pct(h) }}>{String(h).padStart(2, "0")}:00</span>)}</div></div>
      </div></div>
      {open && <ul aria-live="polite" className="max-h-52 divide-y divide-line overflow-y-auto border-t border-line bg-raised/60">{open.map((x, i) => { const body = <><time className="w-16 shrink-0 text-ink-3">{timeS(x.at)}</time><span className="min-w-0 flex-1"><span className="font-medium">{x.title}</span>{x.camera && <span className="text-ink-3">, {x.camera}</span>}</span>{x.simulated && <ModeTag mode="demo" className="!text-[0.75rem]" />}</>; return <li key={i}>{x.event_id ? <Link to={`/hodisalar/${x.event_id}`} className="flex items-center gap-3 px-4 py-2 hover:bg-raised">{body}</Link> : <span className="flex items-center gap-3 px-4 py-2">{body}</span>}</li>; })}</ul>}
    </section>
  );
}
