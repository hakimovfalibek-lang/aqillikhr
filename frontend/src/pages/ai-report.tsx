import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, FileText, RefreshCw, Send } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { dateTime, group, hours, short, signed, som, timeS, when } from "../lib/format";
import { CAMERA_STATE, EVENT_STATUS, PERIOD_STATUS, RECON, REP_CHANNEL, REP_DELIVERY, REP_STATUS, REP_TRIGGER, SEVERITY, UNIT_KIND } from "../lib/labels";
import type { RepBody, RepFull } from "../lib/types";
import { Badge, Button, cx, Empty, Facts, Notice, PageHead, Panel, Query, Tbl, useAct, useUI } from "../ui";
import { Bars, MonthBars, NetBars } from "../ui/finance";
import { Change, DayBars, Evidence, Metrics, REP } from "../ui/report";
import { ModeTag } from "../ui/vision";

const BUSY = ["queued", "generating"];

export default function AiReportPage() {
  const { id } = useParams(), { can } = useAuth(), me = useMe(), nav = useNavigate(), { ask } = useUI(), manage = can("reports.manage");
  const q = useQuery({ queryKey: ["ai-reports", "one", id], queryFn: () => api.get<RepFull>(`/reports/${id}`), refetchInterval: (x) => (x.state.data && BUSY.includes(x.state.data.status) ? 800 : x.state.data?.deliveries.some((d) => d.status === "queued") ? 4_000 : false) });
  const again = useAct(() => api.post<{ id: string }>(`/reports/${id}/regenerate`), { ok: tx("ai_report.qayta_hisoblash_boshlandi_eski_nusxa"), keys: REP, done: (r) => nav(`/ai-hisobotlar/${r.id}`) });
  const file = useAct((ext: string) => api.download(`/reports/${id}/${ext}`));
  const r = q.data, v = r?.report;
  return (
    <>
      <PageHead back={{ to: "/ai-hisobotlar", label: tx("common.ai_hisobotlar") }} title={r?.title ?? tx("common.hisobot")} text={v && <span className="inline-flex flex-wrap items-center gap-x-2.5 gap-y-1">{v.is_demo && <ModeTag mode="demo" />}<span>{v.org}. {v.scope.text}.</span></span>}>
        {v && <><Button busy={file.isPending && file.variables === "pdf"} onClick={() => file.mutate("pdf")}><FileText size={17} />PDF</Button><Button busy={file.isPending && file.variables === "xlsx"} onClick={() => file.mutate("xlsx")}><FileSpreadsheet size={17} />Excel</Button></>}
        {manage && r && !BUSY.includes(r.status) && <Button busy={again.isPending} onClick={async () => (r.status === "failed" || (await ask({ title: tx("ai_report.qayta_tuzish"), text: tx("ai_report.shu_davr_hozirgi_yozuvlar_boyicha"), ok: tx("ai_report.qayta_tuzish") }))) && again.mutate()}><RefreshCw size={16} />{tx("ai_report.qayta_tuzish")}</Button>}
      </PageHead>
      <Query q={q} rows={12}>{(r) => (
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_330px]">
          <div className="min-w-0 space-y-4">
            {BUSY.includes(r.status) && <Notice>{tx("ai_report.hisobot_tuzilmoqda_yozuvlar_yigilmoqda_va")}{r.last_error && tx("ai_report.oldingi_urinish_qayta_uriniladi", { 0: r.last_error })}</Notice>}
            {r.status === "failed" && <Notice tone="orange">{rich("ai_report.hisobot_tuzilmadi_qayta_tuzish_tugmasini", { 0: r.last_error })}</Notice>}
            {r.status === "validated" && !r.report && <Empty title={tx("ai_report.bu_nusxani_korsatib_bolmaydi")}>{tx("ai_report.u_tuzilganda_siz_biriktirilgan_bolinmalar")}</Empty>}
            {r.report && <Body v={r.report} />}
          </div>
          <Aside r={r} demo={me.org.is_demo} manage={manage} />
        </div>)}</Query>
    </>
  );
}

function Body({ v }: { v: RepBody }) {
  const { can } = useAuth(), many = v.groups.length > 1, crit = v.kind === "critical", M = Object.fromEntries(v.metrics.map((m) => [m.key, m])), kpi = v.metrics.filter((m) => m.kpi), s = v.series, fin = v.finance;
  let n = 0;
  const T = (t: string): ReactNode => `${++n}. ${t}`;
  const trend = v.metrics.filter((m) => m.change && (m.change.direction !== "same" || m.kpi) && m.group !== "finance" && m.group !== "payroll"), late = (v.attendance ?? []).filter((a) => a.late || a.absent).sort((a, b) => b.absent - a.absent || b.late - a.late).slice(0, 12), ops = !!v.incidents;
  return (
    <>
      <Panel title={T(tx("ai_report.qisqa_xulosa"))}>
        <div className="max-w-[80ch] space-y-2 text-[1.0625rem] leading-relaxed">{v.groups.map((g) => { const t = v.summary.filter((x) => x.group === g.key).map((x) => x.text).join(" "); return t && <p key={g.key}>{many && <b className="font-medium">{g.label}. </b>}<span className="text-ink-2">{t}</span></p>; })}</div>
        <p className="mt-3 text-[0.875rem] text-ink-3">{v.engine.text}</p>
        {v.event && <div className="mt-4 border-t border-line pt-4"><Facts items={[[tx("common.hodisa"), <Link className="link" to={`/hodisalar/${v.event.id}`}>№{v.event.number} {v.event.title}</Link>], [tx("common.joy"), [v.event.place, v.event.camera, v.event.zone].filter(Boolean).join(", ")], [tx("common.vaqt"), `${dateTime(v.event.at).split(",")[0]}, ${timeS(v.event.at)}`], [tx("ai_report.tavsif"), v.event.description], [tx("ai_report.ishlagan_qoida"), v.event.rules.join("; ") || "—"], ...(v.event.recon_summary ? [[tx("common.hujjat"), v.event.recon_summary] as [string, ReactNode]] : []), ...(v.event.exposure ? [[tx("common.ehtimoliy_xavf"), `${som(v.event.exposure)} (baho, xarajat emas)`] as [string, ReactNode]] : [])]} /></div>}
      </Panel>
      {!crit && kpi.length > 0 && <Panel title={T(tx("common.asosiy_korsatkichlar"))} action={<span className="text-[0.875rem] text-ink-3">{rich("ai_report.taqqoslash", { 0: v.previous.label })}</span>}>
        <Metrics items={kpi} />
      </Panel>}
      {ops && !crit && <Panel title={T(tx("ai_report.muhim_hodisalar"))} flush>
        {s.incidents && <div className="p-4"><DayBars x={s.x} hourly={s.hourly} sets={[{ key: "incidents", label: tx("common.hodisalar"), v: s.incidents, color: "var(--color-blue)" }, { key: "zone", label: tx("common.zona_buzilishi"), v: s.zone ?? [], color: "var(--color-orange)" }, { key: "people", label: tx("common.odam_2"), v: s.people ?? [], color: "var(--color-person)" }, { key: "vehicles", label: tx("common.transport_2"), v: s.vehicles ?? [], color: "var(--color-vehicle)" }]} /></div>}
        {v.incidents!.length === 0 ? <Empty title={tx("ai_report.tekshiruv_talab_qiladigan_hodisa_bolmagan")} /> : <ul className="divide-y divide-line border-t border-line">{v.incidents!.map((e) => <li key={e.id}><Link to={`/hodisalar/${e.id}`} className="flex items-center gap-3.5 px-4 py-2.5 hover:bg-raised"><span className={cx("w-1 shrink-0 self-stretch rounded-full", e.severity === "critical" ? "bg-orange" : "bg-amber")} title={SEVERITY[e.severity].text} /><span className="min-w-0 flex-1"><span className="block">{e.title}{e.simulated && <span className="text-ink-3">{tx("ai_report.demo_simulyatsiya")}</span>}</span><span className="block text-[0.8125rem] text-ink-3">№{e.number}, {e.camera}, {when(e.at)}</span></span><Badge of={EVENT_STATUS} k={e.status} /></Link></li>)}</ul>}
        {Number(M.incidents?.value ?? 0) > v.incidents!.length && <p className="border-t border-line px-4 py-2.5 text-[0.875rem] text-ink-3">{rich("ai_report.jami_ta_hodisadan_eng_muhim", { 0: M.incidents.text, 1: v.incidents!.length })}</p>}
        {!!v.discrepancies?.length && <><h3 className="border-t border-line px-4 pt-4 pb-1">{tx("ai_report.hujjatdan_farqlar")}</h3><Tbl><thead><tr><th>{tx("common.hodisa")}</th><th>{tx("common.mahsulot")}</th><th className="r">{tx("ai_report.kuzatildi")}</th><th className="r">{tx("ai_report.hujjatda")}</th><th>{tx("common.hujjat")}</th></tr></thead><tbody>{v.discrepancies.slice(0, 10).map((x) => <tr key={x.id}><td><Link className="link" to={`/hodisalar/${x.id}`}>№{x.number}</Link>, {when(x.at)}</td><td>{x.product ?? "—"}</td><td className="r">{group(x.observed)}</td><td className="r">{group(x.documented)}</td><td>{x.document ? `№${x.document}` : RECON[x.recon].text}</td></tr>)}</tbody></Tbl></>}
        {!!v.cameras?.length && <p className="border-t border-line px-4 py-3 text-[0.875rem] text-ink-2">{tx("ai_report.kameralar")} {v.cameras.map((c, i) => <span key={c.id}>{i > 0 && ", "}{c.name} ({(c.state === "demo" ? tx("ai_report.demo_yozuv") : CAMERA_STATE[c.state]?.text ?? c.state).toLowerCase()})</span>)}.</p>}
      </Panel>}
      {(fin || v.payroll) && <Panel title={T(tx("ai_report.moliyaviy_xulosa"))}>
        <div className="space-y-6">
          {fin && <>
            <Tbl className="money"><thead><tr><th>{tx("ai_report.korsatkich_som")}</th><th className="r">{v.period.label}</th><th className="r">{tx("common.oldingi_davr")}</th><th className="r">{tx("ai_report.farq")}</th></tr></thead><tbody>{["revenue", "expenses", "operating", "payroll_expense", "losses", "net", "mtd_revenue", "mtd_expenses", "mtd_net", "exposure"].filter((k) => M[k] && (k !== "exposure" || Number(M[k].value) > 0)).map((k) => <tr key={k} className={k === "net" || k === "mtd_net" ? "font-medium" : ""}><td>{M[k].label}</td><td className="r">{M[k].text}</td><td className="r">{M[k].previous_text ?? <span className="text-ink-3">{tx("common.taqqoslanmagan")}</span>}</td><td className="r"><Change c={M[k].change} /></td></tr>)}</tbody></Tbl>
            {fin.months.length > 0 && <MonthBars data={fin.months.map((m) => ({ ...m, in_range: m.month.slice(0, 7) >= v.period.start.slice(0, 7) || v.kind !== "monthly" }))} picked="" onPick={() => undefined} />}
            <div className="grid items-start gap-6 lg:grid-cols-2">
              <section><h3 className="mb-1">{tx("common.sex_va_omborlar_natijasi")}</h3><div className="-mx-4"><NetBars rows={fin.units.map((u) => ({ key: u.id, label: u.name, sub: tx("ai_report.daromad_xarajat", { 0: UNIT_KIND[u.kind], 1: short(u.revenue), 2: short(u.expenses) }), net: u.net, before: fin.comparable ? u.previous_net : undefined }))} /></div></section>
              {fin.categories.expense.length > 0 && <section><h3 className="mb-3">{tx("common.xarajat_turkumlari")}</h3><Bars color="var(--color-expense)" rows={fin.categories.expense.slice(0, 7).map((c) => ({ key: c.category, label: c.label, amount: c.amount }))} /></section>}
            </div>
            {Number(fin.unallocated.expenses) + Number(fin.unallocated.revenue) > 0 && <p className="text-[0.875rem] text-ink-3">{rich("ai_report.bolinmalarga_taqsimlanmagan_natija_som", { 0: signed(fin.unallocated.net) })}</p>}
          </>}
          {v.payroll && <section><h3 className="mb-2">{tx("common.ish_haqi")}</h3>{v.payroll.periods.length === 0 ? <p className="text-ink-3">{tx("ai_report.bu_davrda_tugagan_ish_haqi")}</p> : <ul className="space-y-2">{v.payroll.periods.map((p) => <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1"><Link className="link" to={`/ish-haqi/${p.id}`}>{p.name}</Link><Badge of={PERIOD_STATUS} k={p.status} /><span className="tabular-nums">{som(p.total)}</span></li>)}</ul>}</section>}
        </div>
      </Panel>}
      {!crit && (trend.length > 0 || !!v.units?.length) && v.groups.some((g) => g.key !== "finance" && g.key !== "payroll") && <Panel title={T(tx("ai_report.ozgarishlar_va_taqqoslash"))} flush action={<span className="text-[0.875rem] text-ink-3">{v.previous.label} → {v.period.label}</span>}>
        {trend.length === 0 ? <p className="px-4 py-4 text-ink-2">{tx("ai_report.oldingi_davr_uchun_yetarli_malumot")}</p> : <>
          <ul className="divide-y divide-line">{trend.filter((m) => m.change!.direction !== "same").map((m) => <li key={m.key} className="flex items-baseline gap-3 px-4 py-2"><span className="min-w-0 flex-1">{m.label}</span><span className="shrink-0 tabular-nums"><span className="text-ink-3">{m.previous_text} → </span><b className="font-medium">{m.text}</b></span><span className="w-24 shrink-0 text-right text-[0.9375rem] sm:w-40"><Change c={m.change} />{m.change!.pct_text && <span className="ml-2 text-ink-3 max-sm:hidden">{m.change!.direction === "up" ? "+" : "−"}{m.change!.pct_text}</span>}</span></li>)}</ul>
          {trend.some((m) => m.change!.direction === "same") && <p className="border-t border-line px-4 py-2.5 text-[0.875rem] text-ink-3">{tx("ai_report.ozgarmagan")} {trend.filter((m) => m.change!.direction === "same").map((m) => `${m.label.toLowerCase()} (${m.text})`).join(", ")}.</p>}
        </>}
        {!!v.units?.length && !!v.unit_columns?.length && <><h3 className="border-t border-line px-4 pt-4 pb-1">{tx("ai_report.bolinmalar_boyicha")}</h3><Tbl><thead><tr><th>{tx("common.bolinma")}</th>{v.unit_columns.map((c) => <th key={c.key} className="r max-w-28 !whitespace-normal">{c.label}</th>)}</tr></thead><tbody>{v.units.map((u) => <tr key={u.id}><td>{u.name}<span className="block text-[0.8125rem] text-ink-3">{UNIT_KIND[u.kind]}</span></td>{v.unit_columns!.map((c) => <td key={c.key} className="r">{u.metrics[c.key] ?? "—"}</td>)}</tr>)}</tbody></Tbl></>}
        {s.present && s.present.some(Boolean) && <div className="border-t border-line p-4"><DayBars x={s.x} hourly={s.hourly} sets={[{ key: "present", label: tx("ai_report.ishga_kelganlar"), v: s.present, color: "var(--color-green)" }, { key: "late", label: tx("ai_report.kechikishlar"), v: s.late ?? [], color: "var(--color-amber)" }]} /></div>}
        {late.length > 0 && <><h3 className="border-t border-line px-4 pt-4 pb-1">{tx("ai_report.kechikish_yoki_kelmagan_kuni_bor")}</h3><Tbl><thead><tr><th>{tx("common.xodim")}</th><th className="r">{tx("ai_report.kelgan_kun")}</th><th className="r">{tx("ai_report.kechikish")}</th><th className="r">{tx("common.kelmagan")}</th><th className="r">{tx("common.qoshimcha")}</th></tr></thead><tbody>{late.map((a) => <tr key={a.code}><td>{a.name}<span className="block text-[0.8125rem] text-ink-3">{a.position}</span></td><td className="r">{a.days}</td><td className="r">{a.late}</td><td className="r">{a.absent}</td><td className="r">{a.overtime_minutes ? hours(a.overtime_minutes) : "—"}</td></tr>)}</tbody></Tbl></>}
      </Panel>}
      <Panel title={T(tx("ai_report.tahliliy_kuzatuvlar"))} flush>
        {v.observations.length === 0 ? <Empty title={tx("ai_report.etibor_talab_qiladigan_ozgarish_topilmadi")} /> : <ul className="divide-y divide-line">{v.observations.map((o, i) => <li key={i} className="flex gap-3 px-4 py-3"><span className={cx("mt-0.5 w-1 shrink-0 self-stretch rounded-full", o.severity === "critical" ? "bg-orange" : o.severity === "warning" ? "bg-amber" : "bg-blue")} title={SEVERITY[o.severity].text} /><div className="min-w-0"><p>{o.text}</p><Evidence e={o.evidence} refs={can("events.view")} /></div></li>)}</ul>}
      </Panel>
      <Panel title={T(tx("ai_report.tavsiya_etilgan_amallar"))} className="border-dashed !border-line-2">
        <p className="mb-3 text-[0.875rem] text-ink-3">{tx("ai_report.bular_taklif_fakt_emas_tizim")}</p>
        {v.recommendations.length === 0 ? <p>{tx("ai_report.alohida_amal_talab_qilinmaydi")}</p> : <ul className="space-y-3">{v.recommendations.map((x, i) => <li key={i}><p>{x.text}</p><p className="text-[0.8125rem] text-ink-3">{rich("ai_report.sabab", { 0: x.because.toLowerCase() })} {x.link && <Link className="link" to={x.link}>{tx("common.ochish")}</Link>}</p></li>)}</ul>}
      </Panel>
      <Panel title={T(tx("ai_report.manba_va_cheklovlar"))}>
        <Facts items={[[tx("common.davr"), v.period.label], [tx("common.taqqoslash_davri"), v.previous.label], [tx("ai_report.yigilgan_vaqt"), tx("ai_report.toshkent", { 0: dateTime(v.source.collected_at) })], ...Object.entries(v.source.counts).map(([k, x]) => [k, String(x)] as [string, ReactNode]), [tx("ai_report.tekshiruv"), tx("ai_report.ta_mustaqil_hisob_mos_keldi", { 0: v.source.checks })], [tx("ai_report.nusxa_izi"), <span className="break-all text-[0.875rem]" title={v.source.digest}>{v.source.digest.slice(0, 24)}…</span>]]} />
        {v.gaps.length > 0 && <ul className="mt-4 list-disc space-y-1 border-t border-line pt-3 pl-5 text-ink-2">{v.gaps.map((g) => <li key={g}>{g}</li>)}</ul>}
      </Panel>
    </>
  );
}

function Aside({ r, demo, manage }: { r: RepFull; demo: boolean; manage: boolean }) {
  const retry = useAct((id: string) => api.post(`/reports/${r.id}/deliveries/${id}/retry`), { ok: tx("ai_report.qayta_yuborishga_qoyildi"), keys: REP });
  return (
    <aside className="min-w-0 space-y-4 xl:sticky xl:top-20">
      <Panel title={tx("ai_report.kanallar")} flush action={<Badge of={REP_STATUS} k={r.status} />}>
        {r.deliveries.length === 0 ? <p className="px-4 py-4 text-ink-3">{tx("ai_report.hisobot_tayyor_bolgach_har_kanal")}</p> : <ul className="divide-y divide-line">{r.deliveries.map((d) => (
          <li key={d.id} className="px-4 py-2.5"><div className="flex items-center justify-between gap-3"><span className="min-w-0"><span className="font-medium">{REP_CHANNEL[d.channel]}</span>{d.recipient && <span className="block truncate text-[0.875rem] text-ink-2">{d.recipient}</span>}</span><Badge of={REP_DELIVERY} k={d.status} /></div>
            <p className="mt-0.5 text-[0.8125rem] text-ink-3">{when(d.at)}{d.detail && d.status !== "simulated" && d.status !== "not_linked" && `. ${d.detail}`}{d.attempts > 1 && tx("ai_report.urinish", { 0: d.attempts })}</p>
            {d.can_retry && <Button small className="mt-2" busy={retry.isPending && retry.variables === d.id} onClick={() => retry.mutate(d.id)}><RefreshCw size={14} />{d.status === "not_linked" ? tx("ai_report.ulangan_bolsa_yuborish") : tx("common.qayta_urinish")}</Button>}
          </li>))}</ul>}
      </Panel>
      {r.report && <Preview r={r} demo={demo} manage={manage} />}
      <Panel title={tx("ai_report.hisobot_haqida")}><Facts items={[[tx("ai_report.raqami"), r.code], [tx("common.sabab"), REP_TRIGGER[r.trigger]], ...(r.creator ? [[tx("ai_report.soragan"), r.creator] as [string, ReactNode]] : []), [tx("common.yaratilgan"), dateTime(r.created_at)], [tx("common.tekshirilgan"), dateTime(r.generated_at)], ...(r.suppressed ? [[tx("ai_report.takror_signal"), `${r.suppressed} ta, alohida yuborilmagan`] as [string, ReactNode]] : [])]} />
        {r.versions.length > 0 && <div className="mt-4 border-t border-line pt-3"><h3 className="mb-1.5">{tx("ai_report.nusxalar")}</h3><ul className="space-y-1">{r.versions.map((x) => <li key={x.id}>{x.id === r.id ? <b className="font-medium">{x.code}{rich("ai_report.ochiq", { 0: when(x.created_at) })}</b> : <Link className="link" to={`/ai-hisobotlar/${x.id}`}>{x.code}, {when(x.created_at)}</Link>}</li>)}</ul></div>}
      </Panel>
    </aside>
  );
}

function Preview({ r, demo, manage }: { r: RepFull; demo: boolean; manage: boolean }) {
  const [role, setRole] = useState(""), q = useQuery({ queryKey: ["ai-reports", "tg", r.id, role], queryFn: () => api.get<{ text: string | null; role_label: string; simulated: boolean; attach_pdf: boolean }>(`/reports/${r.id}/telegram${qs({ role })}`) });
  return (
    <Panel title={<span className="flex items-center gap-2"><Send size={17} className="text-ink-3" />{tx("ai_report.telegram_korinishi")}</span>} action={demo && <ModeTag mode="demo" />}>
      {manage && <label className="mb-3 block text-[0.8125rem] text-ink-3">{tx("ai_report.kim_uchun")}<select className="ctl mt-1 !text-[0.9375rem]" value={role} onChange={(e) => setRole(e.target.value)}><option value="">{tx("ai_report.men_uchun")}</option><option value="director">{tx("common.direktor")}</option><option value="manager">{tx("common.menejer")}</option><option value="hr">{tx("common.hr_menejer")}</option><option value="accountant">{tx("common.hisobchi")}</option></select></label>}
      <Query q={q} rows={6}>{(d) => d.text === null ? <p className="text-ink-2">{rich("ai_report.roliga_bu_hisobot_yuborilmaydi", { 0: d.role_label })}</p> : (
        <div className="rounded-[14px] rounded-bl-[4px] bg-raised px-3.5 py-3 text-[0.9375rem]" data-testid="tg-matn">
          {d.attach_pdf && <span className="mb-2 flex items-center gap-2.5 border-b border-line pb-2"><span className="grid size-9 shrink-0 place-items-center rounded-full bg-action text-white"><FileText size={17} /></span><span className="min-w-0 truncate">aqillik-hr-{r.code}.pdf</span></span>}
          <p className="break-words whitespace-pre-line">{d.text}</p>
        </div>)}</Query>
      <p className="mt-2.5 text-[0.8125rem] text-ink-3">{demo ? tx("ai_report.bu_xabar_hech_kimga_yuborilmagan") : tx("ai_report.har_kim_oz_roliga_tegishli")}</p>
    </Panel>
  );
}
