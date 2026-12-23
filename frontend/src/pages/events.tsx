import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Film, Image as Img } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { api, qs } from "../lib/api";
import { when } from "../lib/format";
import { useCameras, useFilters, useSearchBox, useWarehouses } from "../lib/hooks";
import { CATEGORY, EVENT_STATUS, RECON, SEVERITY } from "../lib/labels";
import type { EventBrief, Page } from "../lib/types";
import { Badge, Button, cx, DateRange, Empty, PageHead, Pager, Panel, Query, Tabs, Tbl, Th } from "../ui";
import { DayAnalysis } from "../ui/day";
import { ModeTag, Shot } from "../ui/vision";
import { useAuth } from "../lib/auth";

const OPEN = ["new", "under_review"];

export default function Events() {
  const f = useFilters(), nav = useNavigate(), wh = useWarehouses(), cams = useCameras(), see = useAuth().can("evidence.view");
  const st = f.sp.getAll("status"), all = f.get("scope") === "all";
  const keys = ["scope", "category", "severity", "camera_id", "warehouse_id", "recon", "mine", "date_from", "date_to", "q", "sort", "order", "page"];
  const url = "/events" + qs({ ...Object.fromEntries(keys.map((k) => [k, f.get(k)])), status: st });
  const q = useQuery({ queryKey: ["events", url], queryFn: () => api.get<Page<EventBrief> & { counts: Record<string, number> }>(url), refetchInterval: 15_000, placeholderData: keepPreviousData });
  const search = useSearchBox(f.get("q"), (v) => f.set({ q: v }));
  const active = keys.some((k) => !["page", "scope", "sort", "order"].includes(k) && f.get(k)) || st.length > 0;
  const c = q.data?.counts ?? {}, sel = st.slice().sort().join();
  const chips: [string, string[], number][] = [[tx("common.barchasi"), [], Object.values(c).reduce((a, b) => a + b, 0)], [tx("events.ochiq"), OPEN, (c.new ?? 0) + (c.under_review ?? 0)], ...Object.entries(EVENT_STATUS).map(([k, v]) => [v.text, [k], c[k] ?? 0] as [string, string[], number])];
  const { can } = useAuth(), tab = f.get("tab") === "tahlil" && can("dashboard.view") ? "tahlil" : "royxat";
  return (
    <>
      <PageHead title={tx("common.hodisalar")} text={tx("events.ai_signali_aybning_isboti_emas")} />
      <Tabs label={tx("common.hodisalar")} value={tab} items={[["royxat", tx("events.tab_list")], ["tahlil", tx("events.tab_day")]]} onChange={(t) => f.set({ tab: t === "royxat" ? null : t })} />
      {tab === "tahlil" ? <DayAnalysis /> : <>
      <div className="mb-3 flex gap-1.5 overflow-x-auto pb-1" role="group" aria-label={tx("events.holat_boyicha_saralash")}>
        {chips.map(([t, v, n]) => { const on = v.slice().sort().join() === sel; return <button key={t} type="button" aria-pressed={on} onClick={() => f.set({ status: v })} className={cx("min-h-9 rounded-ctl border px-3 whitespace-nowrap", on ? "border-action bg-action text-white" : "border-line bg-panel text-ink-2 hover:border-ink-3")}>{t} <span className={on ? "text-white" : "text-ink-3"}>{n}</span></button>; })}
      </div>
      <Panel flush>
        <div className="filters">
          <input {...search} type="search" className="ctl" placeholder={tx("events.raqam_nom_yoki_kamera")} aria-label={tx("common.qidirish")} />
          <select className="ctl" aria-label={tx("common.turi")} value={f.get("scope")} onChange={(e) => f.set({ scope: e.target.value })}><option value="">{tx("events.faqat_signallar")}</option><option value="all">{tx("common.butun_jurnal")}</option></select>
          <select className="ctl" aria-label={tx("common.muhimlik")} value={f.get("severity")} onChange={(e) => f.set({ severity: e.target.value })}><option value="">{tx("common.muhimlik")}</option>{Object.entries(SEVERITY).filter(([k]) => all || k !== "info").map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>
          <select className="ctl" aria-label={tx("events.hujjat_holati")} value={f.get("recon")} onChange={(e) => f.set({ recon: e.target.value })}><option value="">{tx("events.hujjat_holati")}</option>{Object.entries(RECON).map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>
          <select className="ctl" aria-label={tx("events.hodisa_turi")} value={f.get("category")} onChange={(e) => f.set({ category: e.target.value })}><option value="">{tx("common.barcha_turlar")}</option>{Object.entries(CATEGORY).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
          <select className="ctl" aria-label={tx("events.ombor_yoki_kamera")} value={f.get("camera_id") ? "c" + f.get("camera_id") : f.get("warehouse_id") ? "w" + f.get("warehouse_id") : ""} onChange={(e) => { const v = e.target.value; f.set({ camera_id: v[0] === "c" ? v.slice(1) : null, warehouse_id: v[0] === "w" ? v.slice(1) : null }); }}>
            <option value="">{tx("events.ombor_kamera")}</option><optgroup label={tx("common.omborlar")}>{wh.data?.map((w) => <option key={w.id} value={"w" + w.id}>{w.name}</option>)}</optgroup><optgroup label={tx("common.kameralar")}>{cams.data?.map((x) => <option key={x.id} value={"c" + x.id}>{x.name}</option>)}</optgroup>
          </select>
          <DateRange from={f.get("date_from")} to={f.get("date_to")} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} />
        </div>
        <Query q={q}>
          {(d) => d.items.length === 0 ? (
            active ? <Empty title={tx("events.bu_filtrga_mos_hodisa_yoq")} action={<Button onClick={() => nav("/hodisalar", { replace: true })}>{tx("common.filtrni_tozalash")}</Button>} /> : <Empty title={tx("events.tekshiruv_talab_qiladigan_hodisa_yoq")}>{tx("events.oddiy_harakatlar_butun_jurnal_da")}</Empty>
          ) : (
            <>
              <div className="max-md:hidden"><Tbl>
                <thead><tr><Th k="number" f={f}>№</Th><Th k="severity" f={f}>{tx("common.hodisa")}</Th><Th k="time" f={f}>{tx("common.vaqti")}</Th><Th k="recon" f={f} first="asc">{tx("common.hujjat_tekshiruvi")}</Th><th>{tx("common.masul")}</th><Th k="status" f={f} first="asc">{tx("common.holat")}</Th></tr></thead>
                <tbody>{d.items.map((e) => (
                  <tr key={e.id} data-link className="cursor-pointer" onClick={(x) => { if (!(x.target as HTMLElement).closest("a")) nav(`/hodisalar/${e.id}`); }}>
                    <td className="text-ink-3">{e.number}</td>
                    <td><div className="flex gap-3">{see && <Shot e={e} className="hidden w-24 self-start lg:block" />}<div className="min-w-0"><Link to={`/hodisalar/${e.id}`} className="font-medium hover:underline">{e.title}</Link><span className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.875rem] text-ink-3"><Badge of={SEVERITY} k={e.severity} />{e.source === "demo" && <ModeTag mode="demo" className="!text-[0.75rem]" />}<span className="min-w-0">{e.camera}{e.zone && `, ${e.zone}`}</span>{e.evidence.includes("image") && <Img size={15} aria-label={tx("events.rasm_bor")} />}{e.evidence.includes("video") && <Film size={15} aria-label={tx("events.klip_bor")} />}</span></div></div></td>
                    <td className="whitespace-nowrap">{when(e.occurred_at)}</td>
                    <td><Badge of={RECON} k={e.recon_status} /></td>
                    <td className={e.assignee ? "" : "text-ink-3"}>{e.assignee ?? tx("common.belgilanmagan")}</td>
                    <td><Badge of={EVENT_STATUS} k={e.status} /></td>
                  </tr>))}</tbody>
              </Tbl></div>
              <ul className="divide-y divide-line md:hidden">{d.items.map((e) => <li key={e.id}><Link to={`/hodisalar/${e.id}`} className="block space-y-1.5 px-4 py-3"><span className="block font-medium">{e.title}</span><span className="block text-[0.875rem] text-ink-3">№{e.number}, {e.camera}, {when(e.occurred_at)}</span><span className="flex flex-wrap gap-1.5"><Badge of={SEVERITY} k={e.severity} /><Badge of={EVENT_STATUS} k={e.status} /><Badge of={RECON} k={e.recon_status} /></span></Link></li>)}</ul>
              <Pager d={d} onPage={(p) => f.set({ page: String(p) })} />
            </>
          )}
        </Query>
      </Panel>
      </>}
    </>
  );
}
