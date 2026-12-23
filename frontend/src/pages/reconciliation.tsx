import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Check, CircleHelp, FileDown, FlaskConical, X } from "lucide-react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { dateTime, group, when } from "../lib/format";
import { useFilters } from "../lib/hooks";
import { CRITERIA, DOC_TYPE, EVENT_STATUS, RECON } from "../lib/labels";
import type { Candidate, EventCard, Page } from "../lib/types";
import { Badge, Button, cx, DateRange, Empty, LinkButton, Notice, PageHead, Pager, Panel, Query, Tbl, useAct } from "../ui";
import { Shot } from "../ui/vision";

type Row = EventCard & { recon_status: string; summary: string | null; missing: string[]; candidate: Candidate | null; quantity: string | null; product_code: string | null; direction: string | null; employee: string | null };
interface D extends Page<Row> { counts: Record<string, number>; source: string; last_import_at: string | null; unmatched_total: number; unmatched_documents: { id: string; number: string; doc_type: string; doc_date: string; quantity: string; product: string | null; responsible: string | null }[] }
const SRC: Record<string, ["amber" | "green" | "blue" | "orange" | "gray", string, string]> = {
  demo: ["amber", "Demo", tx("reconciliation.namuna_hujjatlar_haqiqiy_1c_bazasi")], file: ["blue", tx("reconciliation.fayl_importi"), tx("reconciliation.hujjatlar_1cdan_csv_yoki_excel")], connected: ["green", tx("reconciliation.1c_ulangan"), tx("reconciliation.oxirgi_odata_tekshiruvi_muvaffaqiyatli_otgan")],
  error: ["orange", tx("reconciliation.1c_xatosi"), tx("reconciliation.oxirgi_ulanish_muvaffaqiyatsiz_sababi_integratsiyalar")], not_configured: ["gray", tx("reconciliation.sozlanmagan"), tx("reconciliation.hali_birorta_hujjat_yuklanmagan")],
};
const MARK = { match: [Check, "text-green-dark", tx("common.match")], mismatch: [X, "text-orange-dark", tx("common.no_match")], unknown: [CircleHelp, "text-ink-3", tx("common.unknown_match")] } as const;

export default function ReconciliationPage() {
  const { can } = useAuth(), me = useMe(), f = useFilters(), p = { date_from: f.get("date_from"), date_to: f.get("date_to") }, url = "/reconciliation" + qs({ ...p, status: f.get("status"), page: f.get("page") });
  const q = useQuery({ queryKey: ["reconciliation", url], queryFn: () => api.get<D>(url), placeholderData: keepPreviousData });
  const run = useAct((scenario: string) => api.post<EventCard>("/demo/event", { scenario }), { ok: (e) => tx("reconciliation.demo_hodisa_yaratildi", { 0: e.number }), keys: ["reconciliation", "dashboard", "events", "alerts", "monitoring"] });
  const xl = useAct(() => api.download("/reports/reconciliation.xlsx" + qs(p)));
  return (
    <>
      <PageHead title={tx("common.1c_solishtirish")} text={tx("reconciliation.omborda_koringan_tovar_harakati_1c")}>
        <Button busy={xl.isPending} onClick={() => xl.mutate()}><FileDown size={17} />Excel</Button>{can("documents.manage") && <LinkButton v="primary" to="/hujjatlar?import=1">{tx("common.1c_faylini_yuklash")}</LinkButton>}
      </PageHead>
      {me.org.is_demo && can("events.review") && <div className="mb-4 flex flex-wrap items-center gap-2 rounded-panel border border-dashed border-amber/50 bg-amber-soft px-4 py-3"><span className="mr-2 inline-flex items-center gap-2 font-medium"><FlaskConical size={18} className="text-amber-dark" />{tx("reconciliation.demo_skaner")}</span>{[["no_document", tx("reconciliation.hujjatsiz_chiqim")], ["normal", tx("reconciliation.hujjatli_chiqim")]].map(([k, t]) => <Button key={k} small busy={run.isPending && run.variables === k} onClick={() => run.mutate(k)}>{t}</Button>)}</div>}
      <Query q={q} rows={10}>{(d) => { const [tone, name, text] = SRC[d.source]; return (
        <div className="space-y-4">
          <Notice tone={tone} action={<span className="text-[0.875rem] text-ink-2">{d.last_import_at ? tx("reconciliation.oxirgi_yuklash", { 0: when(d.last_import_at) }) : ""}</span>}><b>{name}.</b> {text}</Notice>
          <div className="grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line xl:grid-cols-5">{(["matched", "mismatch", "no_document", "manual_review"] as const).map((k) => <button key={k} type="button" aria-pressed={f.get("status") === k} onClick={() => f.set({ status: f.get("status") === k ? null : k })} className={cx("bg-panel px-4 py-3 text-left hover:bg-raised", f.get("status") === k && "!bg-raised shadow-[inset_0_-3px_0_var(--color-blue)]")}><Badge of={RECON} k={k} /><span className="num mt-2 block text-[1.875rem]">{d.counts[k] ?? 0}</span></button>)}<a href="#hujjatlar" className="max-xl:col-span-2 bg-panel px-4 py-3 hover:bg-raised"><span className="text-[0.875rem] text-ink-2">{tx("reconciliation.harakati_korinmagan_hujjat")}</span><span className="num mt-2 block text-[1.875rem]">{d.unmatched_total}</span></a></div>
          <Panel title={tx("reconciliation.kuzatilgan_harakat_va_hujjat")} flush>
            <div className="filters"><DateRange from={p.date_from} to={p.date_to} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} />{f.get("status") && <Button onClick={() => f.set({ status: null })}>{tx("common.filtrni_tozalash")}</Button>}</div>
            {d.items.length === 0 ? <Empty title={tx("reconciliation.bu_oraliqda_tovar_harakati_yoq")}>{tx("reconciliation.kamera_qutilarni_sanamaydi_miqdorni_skaner")}</Empty> : <ul className="divide-y divide-line">{d.items.map((e) => { const c = e.candidate; return (
              <li key={e.id} className="grid gap-x-5 gap-y-3 px-4 py-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
                <div className="flex gap-3">{can("evidence.view") && <Shot e={e} className="w-28 self-start" />}<div className="min-w-0"><Link to={`/hodisalar/${e.id}`} className="font-medium hover:underline">№{e.number} {e.title}</Link><p className="text-[0.875rem] text-ink-2">{e.direction && DOC_TYPE[e.direction]}, <b className="font-medium text-ink">{group(e.quantity)}</b> {tx("reconciliation.dona_kod")} {e.product_code ?? tx("common.yoq_2")}</p><p className="text-[0.8125rem] text-ink-3">{e.camera}, {when(e.occurred_at)}{e.employee && `, ${e.employee}`}</p></div></div>
                <div className="min-w-0 border-line max-lg:border-t max-lg:pt-3 lg:border-l lg:pl-5">{c ? <><Link to={`/hujjatlar?doc=${c.document_id}`} className="font-medium hover:underline">{DOC_TYPE[c.doc_type]} №{c.number}</Link><p className="text-[0.875rem] text-ink-2"><b className="font-medium text-ink">{group(c.quantity)}</b> {tx("reconciliation.dona")} {c.responsible ?? tx("reconciliation.masul_yoq")}, {when(c.doc_date)}</p><p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[0.8125rem]">{CRITERIA.map(([k, t]) => { const [I, col, txt] = MARK[c.criteria[k]]; return <span key={k} className={cx("inline-flex items-center gap-1", col)}><I size={14} aria-label={txt} />{t}</span>; })}</p></> : <p className="text-ink-2">{e.summary ?? tx("reconciliation.mos_hujjat_topilmadi")}</p>}</div>
                <div className="flex flex-row flex-wrap items-start gap-2 lg:w-44 lg:flex-col lg:items-end"><Badge of={RECON} k={e.recon_status} /><Badge of={EVENT_STATUS} k={e.status} /><LinkButton small to={`/hodisalar/${e.id}`}>{tx("reconciliation.dalilni_korish")}</LinkButton></div>
              </li>); })}</ul>}
            <Pager d={d} onPage={(n) => f.set({ page: String(n) })} />
          </Panel>
          <Panel id="hujjatlar" title={tx("reconciliation.hujjat_bor_harakat_korinmagan")} flush>{d.unmatched_documents.length === 0 ? <Empty title={tx("reconciliation.bunday_hujjat_yoq")} /> : <Tbl><thead><tr><th>{tx("common.hujjat")}</th><th>{tx("common.sana")}</th><th>{tx("common.mahsulot")}</th><th className="r">{tx("common.miqdor")}</th><th>{tx("common.masul")}</th></tr></thead><tbody>{d.unmatched_documents.map((x) => <tr key={x.id}><td><Link className="link" to={`/hujjatlar?doc=${x.id}`}>{DOC_TYPE[x.doc_type]} №{x.number}</Link></td><td className="whitespace-nowrap">{dateTime(x.doc_date)}</td><td>{x.product ?? "—"}</td><td className="r">{group(x.quantity)}</td><td>{x.responsible ?? "—"}</td></tr>)}</tbody></Tbl>}</Panel>
        </div>); }}</Query>
    </>
  );
}
