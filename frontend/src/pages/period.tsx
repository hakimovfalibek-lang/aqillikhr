import { rich, tx } from "../lib/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, FileText, Printer, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { date, dateTime, group, hm, som, todayISO } from "../lib/format";
import { useEmployees } from "../lib/hooks";
import { PERIOD_STATUS } from "../lib/labels";
import type { PeriodFull } from "../lib/types";
import { days } from "../ui/pay";
import { Badge, Button, Dialog, Empty, Field, Form, Notice, PageHead, Panel, Query, useAct, useRefresh, useUI, Tbl } from "../ui";

export default function PeriodPage() {
  const { id } = useParams(), { can } = useAuth(), me = useMe(), nav = useNavigate(), qc = useQueryClient(), refresh = useRefresh(), { ask, toast } = useUI(), [adj, setAdj] = useState(false), emps = useEmployees(adj);
  const q = useQuery({ queryKey: ["period", id], queryFn: () => api.get<PeriodFull>(`/payroll/periods/${id}`) });
  const put = (p: PeriodFull) => { qc.setQueryData(["period", id], p); refresh("periods", "dashboard"); };
  const recalc = useAct(() => api.post<PeriodFull>(`/payroll/periods/${id}/recalculate`), { ok: tx("period.qayta_hisoblandi"), done: put });
  const fin = useAct((ack: boolean) => api.post<PeriodFull>(`/payroll/periods/${id}/finalize`, { acknowledge_warnings: ack }), { ok: tx("period.davr_yakunlandi"), done: put });
  const rm = useAct((aid: string) => api.del<PeriodFull>(`/payroll/periods/${id}/adjustments/${aid}`), { ok: tx("period.tuzatma_ochirildi"), done: put });
  const del = useAct(() => api.del(`/payroll/periods/${id}`), { ok: tx("period.davr_ochirildi"), keys: ["periods", "dashboard"], done: () => nav("/ish-haqi") });
  const dl = useAct((ext: string) => api.download(`/payroll/periods/${id}/export.${ext}`));
  return (
    <Query q={q}>{(p) => {
      const old = p.method === "hourly", draft = p.status === "draft" && can("payroll.manage"), block = p.warnings.some((w) => w.blocking), open = p.end_date > todayISO();
      return (
        <>
          <PageHead back={{ to: "/ish-haqi", label: tx("common.ish_haqi") }} title={p.name} text={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span >{date(p.start_date)} – {date(p.end_date)}</span><Badge of={PERIOD_STATUS} k={p.status} /><span>{old ? rich("period.qoshimcha_ish", { 0: group(p.overtime_multiplier) }) : tx("pay.method_daily")}</span></span>}>
            <Button busy={dl.isPending && dl.variables === "xlsx"} onClick={() => dl.mutate("xlsx")}><FileSpreadsheet size={18} />Excel</Button><Button busy={dl.isPending && dl.variables === "pdf"} onClick={() => dl.mutate("pdf")}><FileText size={18} />PDF</Button><Button onClick={() => window.print()}><Printer size={18} />{tx("period.chop_etish")}</Button>
            {draft && <Button v="primary" busy={fin.isPending} disabled={block || open || p.records.length === 0} title={open ? tx("period.davr_hali_tugamagan") : block ? tx("period.avval_xatolarni_bartaraf_eting") : undefined} onClick={async () => (await ask({ title: tx("period.davrni_yakunlash"), text: <>{rich("period.jami_xodim_yakunlangach_bu_davr", { 0: som(p.total), 1: p.employees })}{p.warnings.length > 0 && <ul className="mt-2 list-disc pl-5 text-amber-dark">{p.warnings.map((w, i) => <li key={i}>{w.text}</li>)}</ul>}</>, ok: tx("period.yakunlash") })) && fin.mutate(true)}>{tx("period.yakunlash")}</Button>}
          </PageHead>
          <p className="print-only mb-3">{me.org.name}{me.org.is_demo && tx("period.demo_malumot")}{rich("period.chop_etilgan", { 0: dateTime(new Date().toISOString()) })}</p>
          <div className="space-y-4">
            {p.warnings.map((w, i) => <Notice key={i} tone={w.blocking ? "orange" : "amber"} action={!w.blocking && can("attendance.manage") && <Link className="link no-print" to={`/davomat?tab=tarix&date_from=${p.start_date}&date_to=${p.end_date}${w.code === "pending" ? "&verification=pending" : ""}`}>{tx("period.davomatni_ochish")}</Link>}>{w.text}</Notice>)}
            {draft && open && <Notice>{rich("period.davr_da_tugaydi_shundan_keyin", { 0: date(p.end_date) })}</Notice>}
            <Panel title={tx("common.hisob_kitob")} flush action={draft && <div className="flex gap-2 no-print"><Button small busy={recalc.isPending} onClick={() => recalc.mutate()}><RefreshCw size={15} />{tx("period.qayta_hisoblash")}</Button><Button small onClick={() => setAdj(true)}>{tx("period.bonus_yoki_ushlanma")}</Button></div>}>
              {p.records.length === 0 ? <Empty title={tx("period.bu_davrda_tasdiqlangan_davomat_yoq")}>{tx("period.davomat_kiritilib_tasdiqlangach_qayta_hisoblash")}</Empty> : (
                <Tbl className="money"><thead><tr><th>{tx("common.xodim")}</th><th className="r">{old ? tx("common.kun") : tx("pay.worked_col")}</th>{old && <><th className="r">{tx("period.oddiy_soat")}</th><th className="r">{tx("common.qoshimcha")}</th></>}<th className="r">{old ? tx("period.stavka") : tx("pay.daily")}</th><th className="r">{tx("period.asosiy")}</th>{old && <th className="r">{tx("period.qoshimcha_ish_2")}</th>}<th className="r">{tx("period.bonus")}</th><th className="r">{tx("period.ushlanma")}</th><th className="r">{tx("period.jami_som")}</th></tr></thead>
                  <tbody>{p.records.map((r) => <tr key={r.employee_id}><td><Link className="hover:underline" to={`/xodimlar/${r.employee_id}`}>{r.employee_name}</Link><span className="block text-[0.875rem] text-ink-3">{r.employee_code}{r.position && `, ${r.position}`}</span></td><td className="r">{old ? days(r.days_worked) : tx("pay.of_days", { 0: days(r.days_worked), 1: r.norm_days })}{!old && r.half_days > 0 && <span className="block text-[0.8125rem] text-ink-3">{tx("pay.with_half", { 0: r.half_days })}</span>}</td>{old && <><td className="r">{hm(r.regular_minutes)}</td><td className="r">{hm(r.overtime_minutes)}</td></>}<td className="r">{[...new Set(r.rates.map((x) => group(x.rate)))].join(" / ") || "—"}</td><td className="r">{group(r.base_amount)}</td>{old && <td className="r">{group(r.overtime_amount)}</td>}<td className="r">{group(r.bonus_amount)}</td><td className="r">{group(r.deduction_amount)}</td><td className="r font-semibold">{group(r.total_amount)}</td></tr>)}</tbody>
                  <tfoot><tr><td colSpan={old ? 9 : 6} className="font-semibold">{tx("common.jami")}</td><td className="r font-semibold">{group(p.total)}</td></tr></tfoot></Tbl>)}
            </Panel>
            {p.adjustments.length > 0 && <Panel title={tx("period.bonus_va_ushlanmalar")} flush><Tbl><thead><tr><th>{tx("common.xodim")}</th><th>{tx("common.turi")}</th><th>{tx("common.sabab")}</th><th className="r">{tx("period.summa")}</th>{draft && <th className="no-print" />}</tr></thead><tbody>{p.adjustments.map((a) => <tr key={a.id}><td>{a.employee ?? "—"}</td><td><Badge tone={a.kind === "bonus" ? "green" : "orange"}>{a.kind === "bonus" ? tx("period.bonus") : tx("period.ushlanma")}</Badge></td><td>{a.reason}</td><td className="r">{som(a.amount)}</td>{draft && <td className="text-right no-print"><Button small v="ghost" onClick={async () => (await ask({ title: tx("period.tuzatmani_ochirish"), text: `${a.reason}: ${som(a.amount)}`, ok: tx("common.ochirish"), danger: true })) && rm.mutate(a.id)}>{tx("common.ochirish")}</Button></td>}</tr>)}</tbody></Tbl></Panel>}
            <p className="text-[0.875rem] text-ink-3">{old ? rich("period.formula_oddiy_soat_stavka_qoshimcha", { 0: group(p.overtime_multiplier) }) : tx("pay.formula")} {p.finalized_at ? tx("period.yakunlangan", { 0: dateTime(p.finalized_at) }) : tx("period.hisoblangan", { 0: dateTime(p.calculated_at) })}.</p>
            {draft && <Button v="ghost" className="no-print" busy={del.isPending} onClick={async () => (await ask({ title: tx("period.qoralama_davrni_ochirish"), text: tx("period.bonus_va_ushlanmalar_ham_ochadi"), ok: tx("common.ochirish"), danger: true })) && del.mutate()}>{tx("period.davrni_ochirish")}</Button>}
          </div>
          {adj && <Dialog title={tx("period.bonus_yoki_ushlanma")} onClose={() => setAdj(false)}><Form submit={tx("common.qoshish")} onCancel={() => setAdj(false)} onSubmit={async (v) => { put(await api.post<PeriodFull>(`/payroll/periods/${id}/adjustments`, v)); toast(tx("period.qoshildi")); setAdj(false); }}>
            <Field label={tx("common.xodim")} name="employee_id">{(x) => <select {...x} required defaultValue=""><option value="" disabled>{tx("common.tanlang")}</option>{emps.data?.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}</select>}</Field>
            <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.turi")} name="kind">{(x) => <select {...x}><option value="bonus">{tx("period.bonus")}</option><option value="deduction">{tx("period.ushlanma")}</option></select>}</Field><Field label={tx("common.summa_som")} name="amount">{(x) => <input {...x} type="number" min="0.01" step="0.01" required />}</Field></div>
            <Field label={tx("common.sabab")} name="reason">{(x) => <input {...x} required minLength={3} maxLength={300} />}</Field>
          </Form></Dialog>}
        </>);
    }}</Query>
  );
}
