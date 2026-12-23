import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { api, qs } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { date, todayISO } from "../lib/format";
import { useFilters } from "../lib/hooks";
import type { Period } from "../lib/types";
import { Button, DateRange, Empty, PageHead, Panel, useAct } from "../ui";

export default function ReportsPage() {
  const { can } = useAuth(), me = useMe(), f = useFilters(), from = f.get("date_from") || todayISO(-30), to = f.get("date_to") || todayISO(), p = qs({ date_from: from, date_to: to });
  const periods = useQuery({ queryKey: ["periods"], queryFn: () => api.get<Period[]>("/payroll/periods"), enabled: can("payroll.view") });
  const dl = useAct((url: string) => api.download(url), { ok: tx("reports.fayl_yuklandi") });
  const xs: [string, string, string, boolean][] = [
    [tx("reports.kamera_hodisalari"), tx("reports.hamma_qaydlar_odam_transport_zona"), `/reports/events.xlsx${p}`, can("events.view")],
    [tx("reports.hodisalar_va_qarorlar"), tx("reports.faqat_tekshiruv_talab_qilganlari_muhimlik"), `/reports/events.xlsx${p}&scope=incidents`, can("events.view")],
    [tx("common.1c_solishtirish"), tx("reports.kuzatilgan_miqdor_va_hujjatdagi_miqdor"), `/reports/reconciliation.xlsx${p}`, can("events.view", "documents.view")],
    ...(me.org.is_demo ? [[tx("reports.daromad_va_xarajatlar_demo"), tx("reports.barcha_holatdagi_yozuvlar_bolinmasi_manbasi"), `/finance/export/entries.xlsx${p}`, can("finance.view")], [tx("reports.sex_va_omborlar_natijasi_demo"), tx("reports.daromad_operatsion_xarajat_ish_haqi"), `/finance/export/profitability.xlsx${p}`, can("finance.view")]] as [string, string, string, boolean][] : []),
    [tx("common.davomat"), tx("reports.kirish_chiqish_kechikish_oddiy_va"), `/attendance/export.xlsx${p}`, can("attendance.view")],
  ];
  const Get = ({ url, t }: { url: string; t: string }) => <Button small aria-label={tx("reports.yuklab_olish", { 0: t })} busy={dl.isPending && dl.variables === url} onClick={() => dl.mutate(url)}><FileDown size={16} />{url.endsWith("pdf") ? "PDF" : "Excel"}</Button>;
  return (
    <>
      <PageHead title={tx("common.jadvallar_eksporti")} text={tx("reports.har_yuklab_olish_audit_jurnaliga")} />
      <div className="space-y-4">
        <Panel flush title={tx("reports.davr_boyicha")}><div className="filters"><DateRange from={from} to={to} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} /></div>
          <ul className="divide-y divide-line">{xs.filter((x) => x[3]).map(([t, d, url]) => <li key={t} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3.5"><span className="min-w-0 flex-1 basis-64"><span className="block font-medium">{t}</span><span className="block text-[0.875rem] text-ink-3">{d}</span></span><Get url={url} t={t} /></li>)}</ul></Panel>
        {can("payroll.view") && <Panel flush title={tx("reports.ish_haqi_vedomostlari")}>{!periods.data?.length ? <Empty title={tx("reports.ish_haqi_davri_yaratilmagan")} /> : <ul className="divide-y divide-line">{periods.data.map((x) => <li key={x.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"><span><span className="block font-medium">{x.name}</span><span className="block text-[0.875rem] text-ink-3">{date(x.start_date)} – {date(x.end_date)}{rich("reports.xodim", { 0: x.employees })}</span></span><span className="flex gap-2"><Get url={`/payroll/periods/${x.id}/export.xlsx`} t={tx("reports.excel", { 0: x.name })} /><Get url={`/payroll/periods/${x.id}/export.pdf`} t={tx("reports.pdf", { 0: x.name })} /></span></li>)}</ul>}</Panel>}
      </div>
    </>
  );
}
