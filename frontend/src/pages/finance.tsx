import { rich, tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, group, short, som, when } from "../lib/format";
import { FIN_STATUS, UNIT_KIND } from "../lib/labels";
import type { FinOverview, FinSums } from "../lib/types";
import { Badge, Button, cx, Empty, LinkButton, PageHead, Panel, Query, useAct } from "../ui";
import { Bars, Delta, DemoNote, EmptyFin, FIN, FinFilters, MonthBars, Net, NetBars, unitNames, useFin } from "../ui/finance";

/** Formula sahifaning o'zi: daromad − xarajat = natija. */
function Formula({ d }: { d: FinOverview }) {
  const t = d.totals, p = d.previous, cell = (label: string, v: string, cls: string, k: keyof FinSums, up: "good" | "bad") => (
    <div className="min-w-0"><p className="text-[0.875rem] text-ink-2">{label}</p><p className={cx("num mt-1 text-[clamp(1.75rem,3.4vw,2.75rem)] whitespace-nowrap", cls)} title={som(v)} data-fin={k}>{short(v)}</p>{d.comparable && <p className="mt-1"><Delta now={v} before={p[k]} up={up} /></p>}<p className="mt-0.5 truncate text-[0.8125rem] text-ink-3" data-exact={k}>{rich("finance.som", { 0: group(v).replace("-", "−") })}</p></div>);
  const op = (x: string) => <span aria-hidden="true" className="num self-center text-[2rem] text-ink-3 max-md:hidden">{x}</span>;
  return (
    <section aria-label={tx("finance.moliyaviy_natija")} className="overflow-hidden rounded-panel border border-line bg-panel">
      <div className="grid gap-x-6 gap-y-5 px-5 py-5 md:grid-cols-[1fr_auto_1fr_auto_1fr]">{cell(tx("finance.tasdiqlangan_daromad"), t.revenue, "text-green-dark", "revenue", "good")}{op("−")}{cell(tx("finance.tasdiqlangan_xarajat"), t.expenses, "text-[var(--color-orange-dark)]", "expenses", "bad")}{op("=")}{cell(tx("finance.moliyaviy_natija"), t.net, Number(t.net) < 0 ? "text-orange-dark" : "text-ink", "net", "good")}</div>
      <dl className="grid grid-cols-2 gap-px border-t border-line bg-line lg:grid-cols-4">{([[tx("profitability.operatsion_xarajat"), t.operating], [tx("common.ish_haqi"), t.payroll], [tx("finance.tasdiqlangan_inventar_zarari"), t.losses], [tx("finance.taqsimlanmagan_umumiy_xarajat"), d.unallocated.expenses]] as const).map(([k, v]) => <div key={k} className="bg-panel px-5 py-3"><dt className="text-[0.8125rem] text-ink-3">{k}</dt><dd className="num mt-0.5 text-[1.375rem]" title={som(v)}>{short(v)}</dd></div>)}</dl>
    </section>
  );
}

/** Hisobga hali kirmagan summalar ataylab alohida, uzuq chiziq ichida. */
function NotCounted({ d }: { d: FinOverview }) {
  const n = d.pending.expense.count + d.pending.losses.count, xs: [string, string, string, string][] = [
    [tx("common.ehtimoliy_xavf"), som(d.exposures.amount), tx("finance.ta_hal_qilinmagan_hodisa_boyicha", { 0: d.exposures.count }), "#xavf"], [tx("finance.tasdiq_kutayotgan_zarar_taklifi"), som(d.pending.losses.amount), tx("finance.ta_taklif", { 0: d.pending.losses.count }), "/moliya/xarajat?status=pending&origin=incident"],
    [tx("finance.tasdiq_kutayotgan_xarajat"), som(d.pending.expense.amount), tx("finance.ta_yozuv", { 0: n - d.pending.losses.count }), "/moliya/xarajat?status=pending"], [tx("finance.tasdiq_kutayotgan_daromad"), som(d.pending.income.amount), tx("finance.ta_yozuv", { 0: d.pending.income.count }), "/moliya/daromad?status=pending"]];
  return (
    <section aria-label={tx("finance.hali_hisobga_kirmagan")} className="rounded-panel border border-dashed border-line-2 bg-panel">
      <p className="px-4 pt-3 font-medium">{tx("finance.hali_hisobga_kirmagan")}</p>
      <div className="grid gap-x-4 sm:grid-cols-2 xl:grid-cols-4">{xs.map(([t, v, s, to]) => { const b = <><span className="block text-[0.875rem] text-ink-2">{t}</span><span className="num mt-0.5 block text-[1.25rem]">{v}</span><span className="block text-[0.8125rem] text-ink-3">{s}</span></>; return to[0] === "#" ? <a key={t} href={to} className="px-4 py-3 hover:bg-raised">{b}</a> : <Link key={t} to={to} className="px-4 py-3 hover:bg-raised">{b}</Link>; })}</div>
      {d.draft_payroll.map((p) => <p key={p.id} className="border-t border-line px-4 py-2.5 text-[0.875rem] text-ink-2">{rich("finance.ish_haqi_hali_yakunlanmagan_xarajatga", { 0: p.name, 1: som(p.total) })} <Link className="link" to={`/ish-haqi/${p.id}`}>{tx("common.davrni_korish")}</Link></p>)}
    </section>
  );
}

export default function FinancePage() {
  const { can } = useAuth(), { f, range, unit, key } = useFin(), url = "/finance/overview" + qs({ ...range, unit });
  const q = useQuery({ queryKey: ["finance", url], queryFn: () => api.get<FinOverview>(url), placeholderData: keepPreviousData, refetchInterval: 30_000 });
  const sim = useAct((kind: "income" | "expense") => api.post<{ number: number; amount: string; unit: string }>("/demo/finance", { kind }), { ok: (r) => tx("finance.demo_hisob_yangilandi", { 0: som(r.amount), 1: r.unit }), keys: FIN });
  const inc = useAct(() => api.post<{ id: string; number: number }>("/demo/event", { scenario: "mismatch" }), { ok: (r) => tx("finance.demo_hodisa_yaratildi_hujjatdan_3", { 0: r.number }), keys: ["events", "alerts", "dashboard", "monitoring", "reconciliation"] });
  return (
    <>
      <PageHead title={tx("common.moliyaviy_korinish")} text={tx("finance.tashkilot_sex_va_omborlar_boyicha")} />
      <FinFilters />
      {can("finance.manage") && <section aria-label={tx("common.demo_ssenariylar")} className="mb-4 flex flex-wrap items-center gap-2 rounded-panel border border-dashed border-amber/50 bg-amber-soft px-4 py-3"><span className="mr-2 inline-flex items-center gap-2 font-medium"><FlaskConical size={18} className="text-amber-dark" />{tx("common.simulyatsiya")}</span>
        <Button small busy={sim.isPending && sim.variables === "income"} onClick={() => sim.mutate("income")}>{tx("finance.daromad_keldi")}</Button><Button small busy={sim.isPending && sim.variables === "expense"} onClick={() => sim.mutate("expense")}>{tx("finance.xarajat_chiqdi")}</Button>
        {can("events.review") && <Button small busy={inc.isPending} onClick={() => inc.mutate()}>{tx("finance.omborda_nomuvofiqlik")}</Button>}{inc.data && <Link className="link text-[0.875rem]" to={`/hodisalar/${inc.data.id}#moliya`}>{rich("finance.hodisani_ochish", { 0: inc.data.number })}</Link>}</section>}
      <Query q={q} rows={10}>{(d) => (
        <div className="space-y-4">
          <Formula d={d} />
          <NotCounted d={d} />
          <MonthBars data={d.months} picked={key.length === 7 ? key : ""} onPick={(mo) => f.set({ davr: key === mo ? null : mo })} />
          <div className="grid items-start gap-4 xl:grid-cols-[1.35fr_1fr]">
            <div className="min-w-0 space-y-4">
            <Panel title={tx("common.sex_va_omborlar_natijasi")} flush action={<Link className="link text-[0.875rem]" to={`/moliya/bolinmalar${qs({ davr: f.get("davr") })}`}>{tx("common.batafsil")}</Link>}>
              <NetBars rows={[...d.units.map((u) => ({ key: u.id, label: u.name, sub: tx("finance.daromad", { 0: UNIT_KIND[u.kind], 1: short(u.revenue) }), net: u.net, ...(d.comparable ? { before: u.previous_net } : {}), to: `/moliya${qs({ davr: f.get("davr"), bolinma: u.id })}` })), { key: "none", label: tx("common.taqsimlanmagan"), sub: tx("finance.umumiy_xarajatlar_hech_kimga_bolinmagan"), net: d.unallocated.net, to: `/moliya${qs({ davr: f.get("davr"), bolinma: "none" })}` }]} />
              <p className="border-t border-line px-4 py-2.5 text-[0.8125rem] text-ink-3">{rich("finance.har_bolinmada_faqat_oziga_yozilgan", { 0: <Net v={d.consolidated.net} /> })}{d.comparable && tx("finance.oq_chiziq_oldingi_davrni_korsatadi")}.</p>
            </Panel>
            <Panel id="xavf" title={tx("finance.ehtimoliy_xavf_hal_qilinmagan_hodisalar")} flush>{d.exposures.items.length === 0 ? <Empty title={tx("finance.baholangan_ochiq_hodisa_yoq")}>{tx("finance.menejer_hodisa_kartasida_miqdor_va")}</Empty> : <ul className="divide-y divide-line">{d.exposures.items.map((x) => { const b = <><span className="min-w-0 flex-1"><span className="block font-medium">№{x.event_number} {x.event_title}</span><span className="block text-[0.875rem] text-ink-3">{x.quantity.replace(/\.?0+$/, "")} × {group(x.unit_value)}, {x.source === "document" ? tx("finance.hujjat_boyicha", { 0: x.document }) : tx("finance.qolda_kiritilgan")}, {when(x.occurred_at)}</span></span><span className="font-medium whitespace-nowrap">{som(x.amount)}</span></>; return <li key={x.id}>{can("events.view") ? <Link to={`/hodisalar/${x.event_id}#moliya`} className="flex items-center gap-4 px-4 py-3 hover:bg-raised">{b}</Link> : <span className="flex items-center gap-4 px-4 py-3">{b}</span>}</li>; })}</ul>}</Panel>
            <Panel title={tx("finance.oxirgi_yozuvlar")} flush action={<LinkButton small to="/moliya/xarajat">{tx("common.xarajatlar")}</LinkButton>}><ul className="divide-y divide-line">{d.recent.map((e) => <li key={e.id}><Link to={`/moliya/${e.kind === "income" ? "daromad" : "xarajat"}?yozuv=${e.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 hover:bg-raised"><span className="min-w-0 flex-1 basis-48"><span className="block truncate">{e.description}</span><span className="block text-[0.8125rem] text-ink-3">{e.code}, {unitNames(e)}, {date(e.entry_date)}</span></span><Badge of={FIN_STATUS} k={e.status} /><span className={cx("w-32 text-right font-medium whitespace-nowrap", e.kind === "income" && "text-green-dark")}>{e.kind === "income" ? "+" : "−"}{group(e.amount)}</span></Link></li>)}</ul></Panel>
            </div>
            <Panel title={tx("common.xarajat_turkumlari")}>{d.categories.expense.length ? <Bars color="var(--color-expense)" rows={d.categories.expense.map((c) => ({ key: c.category, label: c.label, amount: c.amount, to: `/moliya/xarajat${qs({ category: c.category, status: "approved", davr: f.get("davr"), bolinma: unit })}` }))} /> : <EmptyFin />}
              {d.categories.income.length > 0 && <><h3 className="mt-6 mb-3 font-medium">{tx("finance.daromad_turkumlari")}</h3><Bars color="var(--color-revenue)" rows={d.categories.income.map((c) => ({ key: c.category, label: c.label, amount: c.amount, to: `/moliya/daromad${qs({ category: c.category, status: "approved", davr: f.get("davr"), bolinma: unit })}` }))} /></>}</Panel>
          </div>
          <DemoNote />
        </div>)}</Query>
    </>
  );
}
