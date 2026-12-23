import { rich, tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { api, qs } from "../lib/api";
import { useFilters } from "../lib/hooks";
import { SEVERITY } from "../lib/labels";
import type { AlertPage } from "../lib/types";
import { Button, Empty, PageHead, Pager, Panel, Query } from "../ui";
import { AlertRow, useRead } from "../ui/bell";

export default function AlertsPage() {
  const f = useFilters(), read = useRead(), url = "/alerts" + qs({ kind: f.get("kind"), severity: f.get("severity"), unread: f.get("unread"), page: f.get("page") });
  const q = useQuery({ queryKey: ["alerts", url], queryFn: () => api.get<AlertPage>(url), refetchInterval: 15_000, placeholderData: keepPreviousData });
  return (
    <>
      <PageHead title={tx("common.bildirishnomalar")} text={tx("alerts.saytdagi_xabarlar_oqilgan_belgisi_faqat")}>{!!q.data?.unread && <Button busy={read.isPending} onClick={() => read.mutate({ all: true })}><Check size={17} />{rich("alerts.hammasi_oqildi", { 0: q.data.unread })}</Button>}</PageHead>
      <Panel flush>
        <div className="filters">
          <select className="ctl" aria-label={tx("common.turi")} value={f.get("kind")} onChange={(e) => f.set({ kind: e.target.value })}><option value="">{tx("common.barcha_turlar")}</option>{Object.entries(q.data?.kinds ?? {}).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
          <select className="ctl" aria-label={tx("common.muhimlik")} value={f.get("severity")} onChange={(e) => f.set({ severity: e.target.value })}><option value="">{tx("common.muhimlik")}</option>{Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>
          <label className="flex min-h-10 items-center gap-2"><input type="checkbox" className="size-4 accent-blue" checked={f.get("unread") === "true"} onChange={(e) => f.set({ unread: e.target.checked ? "true" : null })} />{tx("alerts.faqat_oqilmagan")}</label>
        </div>
        <Query q={q}>{(d) => d.items.length === 0 ? <Empty title={tx("common.bildirishnoma_yoq")}>{tx("alerts.yangi_hodisa_kamera_uzilishi_yoki")}</Empty> : <><div className="divide-y divide-line">{d.items.map((a) => <AlertRow key={a.id} a={a} onOpen={() => { if (!a.read) read.mutate({ ids: [a.id] }); }} />)}</div><Pager d={d} onPage={(p) => f.set({ page: String(p) })} /></>}</Query>
      </Panel>
    </>
  );
}
