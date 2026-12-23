import { rich, tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileDown, Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, group, monthName, short } from "../lib/format";
import { UNIT_KIND } from "../lib/labels";
import type { FinRow, FinUnit, Profitability } from "../lib/types";
import { Badge, Button, cx, Dialog, Field, Form, PageHead, Panel, Query, Tbl, useAct, useRefresh, useUI } from "../ui";
import { Delta, DemoNote, FIN, FinFilters, Net, NetBars, useFin, useUnits } from "../ui/finance";

/** Oylik natija: nol chizig'idan yuqori foyda, pastda zarar. */
function Spark({ months, label }: { months: FinRow["months"]; label: string }) {
  const xs = months.map((m) => Number(m.net)), hi = Math.max(1, ...xs), lo = Math.min(0, ...xs), H = 34, y = (v: number) => ((hi - v) / (hi - lo)) * H, w = 100 / xs.length;
  return <svg viewBox={`0 0 100 ${H}`} preserveAspectRatio="none" className="h-9 w-32" role="img" aria-label={tx("profitability.oylar", { 0: label, 1: months.map((m) => `${monthName(m.month)} ${short(m.net)}`).join("; ") })}>{xs.map((v, i) => <rect key={i} x={i * w + w * 0.14} width={w * 0.72} y={Math.min(y(0), y(v))} height={Math.max(0.8, Math.abs(y(v) - y(0)))} fill={v < 0 ? "var(--color-expense)" : "var(--color-revenue)"}><title>{`${monthName(months[i].month)}: ${short(v)}`}</title></rect>)}<line x1="0" x2="100" y1={y(0)} y2={y(0)} stroke="var(--color-line-2)" strokeWidth="1" vectorEffect="non-scaling-stroke" /></svg>;
}

export default function ProfitabilityPage() {
  const { can } = useAuth(), { f, range } = useFin(), [kind, setKind] = useState(""), [edit, setEdit] = useState<FinUnit | "new" | null>(null), cmp = f.get("taqqos") === "yil" ? "year" : "previous", url = "/finance/profitability" + qs({ ...range, compare: cmp });
  const q = useQuery({ queryKey: ["finance", url], queryFn: () => api.get<Profitability>(url), placeholderData: keepPreviousData }), xl = useAct(() => api.download("/finance/export/profitability.xlsx" + qs(range)));
  const row = (key: string, name: React.ReactNode, sub: string, r: { current: FinRow["current"]; previous: FinRow["previous"]; months?: FinRow["months"] }, cmpOk: boolean, strong = false) => (
    <tr key={key} className={strong ? "font-medium" : undefined}><td>{name}<span className="block text-[0.8125rem] font-normal text-ink-3">{sub}</span></td><td className="r">{group(r.current.revenue)}</td><td className="r">{group(r.current.operating)}</td><td className="r">{group(r.current.payroll)}</td><td className="r">{group(r.current.losses)}</td><td className="r"><Net v={r.current.net} className="font-medium" /></td>
      <td className="r">{cmpOk ? <><Net v={r.previous.net} /> <span className="block"><Delta now={r.current.net} before={r.previous.net} /></span></> : <span className="text-ink-3">—</span>}</td><td className="r">{r.months && <span className="inline-block"><Spark months={r.months} label={sub} /></span>}</td></tr>);
  return (
    <>
      <PageHead title={tx("common.sex_va_omborlar_natijasi")} text={tx("profitability.har_bolinma_faqat_oziga_togridan")}>
        <Button busy={xl.isPending} onClick={() => xl.mutate()}><FileDown size={17} />Excel</Button>{can("finance.manage") && <Button onClick={() => setEdit("new")}><Plus size={17} />{tx("profitability.sex_qoshish")}</Button>}
      </PageHead>
      <FinFilters units={false}>
        <select className="ctl !w-auto" aria-label={tx("profitability.bolinma_turi")} value={kind} onChange={(e) => setKind(e.target.value)}><option value="">{tx("common.sex_va_omborlar")}</option><option value="workshop">{tx("profitability.faqat_sexlar")}</option><option value="warehouse">{tx("profitability.faqat_omborlar")}</option></select>
        <select className="ctl !w-auto" aria-label={tx("profitability.taqqoslash")} value={cmp} onChange={(e) => f.set({ taqqos: e.target.value === "year" ? "yil" : null })}><option value="previous">{tx("profitability.oldingi_davr_bilan")}</option><option value="year">{tx("profitability.otgan_yilning_shu_davri_bilan")}</option></select>
      </FinFilters>
      <Query q={q} rows={9}>{(d) => { const xs = d.units.filter((u) => !kind || u.kind === kind); return (
        <div className="space-y-4">
          <Panel title={tx("profitability.natija_taqqoslanishi")} flush action={d.comparable && <span className="text-[0.8125rem] text-ink-3">{rich("profitability.oq_chiziq", { 0: date(d.previous_from) })} {date(d.previous_to)}</span>}><NetBars rows={xs.map((u) => ({ key: u.id, label: u.name, sub: UNIT_KIND[u.kind], net: u.current.net, ...(d.comparable ? { before: u.previous.net } : {}), to: `/moliya${qs({ davr: f.get("davr"), bolinma: u.id })}` }))} /></Panel>
          <Panel title={tx("profitability.jadval_som")} flush><Tbl className="money"><thead><tr><th>{tx("common.bolinma")}</th><th className="r">{tx("common.daromad")}</th><th className="r">{tx("profitability.operatsion_xarajat")}</th><th className="r">{tx("common.ish_haqi")}</th><th className="r">{tx("common.inventar_zarari")}</th><th className="r">{tx("common.natija")}</th><th className="r">{tx("common.taqqoslash_davri")}</th><th className="r">{tx("profitability.oylar_2")}</th></tr></thead>
            <tbody>{xs.map((u) => row(u.id, <span className="inline-flex items-center gap-2"><Link className="font-medium hover:underline" to={`/moliya${qs({ davr: f.get("davr"), bolinma: u.id })}`}>{u.name}</Link>{!u.is_active && <Badge>{tx("common.nofaol")}</Badge>}{u.kind === "workshop" && can("finance.manage") && <button type="button" aria-label={tx("common.tahrirlash_2", { 0: u.name })} onClick={() => setEdit(u)} className="text-ink-3 hover:text-ink"><Pencil size={14} /></button>}</span>, UNIT_KIND[u.kind], u, d.comparable))}
              {!kind && row("none", tx("common.taqsimlanmagan"), tx("profitability.umumiy_xarajat_bolinmalarga_bolib_berilmagan"), d.unallocated, d.comparable)}{!kind && row("all", tx("profitability.jami_tashkilot"), tx("profitability.bolinmalar_taqsimlanmagan"), d.consolidated, d.comparable, true)}</tbody></Tbl></Panel>
          {d.draft_payroll.map((p) => <p key={p.id} className="text-[0.875rem] text-ink-2">{rich("profitability.ish_haqi_hali_yakunlanmagan_som", { 0: p.name, 1: group(p.total) })} <Link className="link" to={`/ish-haqi/${p.id}`}>{tx("common.davrni_korish")}</Link></p>)}
          {!d.comparable && <p className={cx("text-[0.875rem] text-ink-3")}>{tx("profitability.taqqoslash_davri_uchun_yozuvlar_toliq")}</p>}
        </div>); }}</Query>
      <DemoNote />
      {edit && <Shop u={edit === "new" ? null : edit} onClose={() => setEdit(null)} />}
    </>
  );
}

function Shop({ u, onClose }: { u: FinUnit | null; onClose: () => void }) {
  const refresh = useRefresh(), { toast } = useUI(); useUnits();
  return (
    <Dialog title={u ? tx("profitability.sexni_tahrirlash") : tx("profitability.sex_qoshish")} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (v) => { const b = { name: v.name, is_active: v.is_active !== "0" }; await (u ? api.put(`/finance/units/${u.id}`, b) : api.post("/finance/units", b)); refresh(...FIN); toast(tx("profitability.sex_saqlandi")); onClose(); }}>
        <Field label={tx("common.nomi")} name="name">{(p) => <input {...p} required minLength={2} maxLength={150} defaultValue={u?.name} placeholder={tx("profitability.yigish_sexi")} />}</Field>
        {u && <Field label={tx("common.holat")} name="is_active" hint={tx("profitability.nofaol_sexga_yangi_yozuv_kiritilmaydi")}>{(p) => <select {...p} defaultValue={u.is_active ? "1" : "0"}><option value="1">{tx("common.faol")}</option><option value="0">{tx("common.nofaol")}</option></select>}</Field>}
        {!u && <p className="text-[0.875rem] text-ink-3">{tx("profitability.omborlar_avtomatik_qoshiladi_ularni_sozlamalarda")}</p>}
      </Form>
    </Dialog>
  );
}
