import { useQuery } from "@tanstack/react-query";
import { Check, ChevronRight, FileText, Film, Send } from "lucide-react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { group, som, todayISO, when } from "../lib/format";
import { rich, tx } from "../lib/i18n";
import { EVENT_STATUS, SEVERITY } from "../lib/labels";
import type { Dashboard, RepSummary } from "../lib/types";
import { Badge, cx, Empty, LinkButton, Notice, PageHead, Panel, Query } from "../ui";
import { days } from "../ui/pay";
import { ModeTag, Shot } from "../ui/vision";

/** Yangi tashkilot uchun ketma-ketlik. Har qadam bazadagi haqiqiy holat bo'yicha belgilanadi. */
function Start({ d }: { d: Dashboard }) {
  const steps: [string, string, string, boolean][] = [
    [tx("dashboard.ombor_va_ish_vaqtini_kiriting"), tx("dashboard.ish_vaqtidan_tashqari_harakat_shu"), "/sozlamalar?tab=omborlar", !!d.day?.warehouses.length],
    [tx("dashboard.smena_va_xodimlarni_qoshing"), tx("dashboard.davomat_va_ish_haqi_shu"), "/xodimlar", !!d.employees?.total],
    [tx("dashboard.kamerani_royxatga_oling"), tx("dashboard.nomi_ombori_va_zonasini_belgilang"), "/kameralar", !!d.cameras?.total],
    [tx("dashboard.kamera_kompyuterini_ulang"), tx("dashboard.kalit_yarating_va_kamera_py"), "/integratsiyalar", !!d.cameras && d.cameras.total > d.cameras.never],
    [tx("dashboard.1c_hujjatlarini_yuklang"), tx("dashboard.harakatlar_kirim_va_chiqim_bilan"), "/hujjatlar?import=1", !!d.movements?.length],
  ];
  const next = steps.findIndex((s) => !s[3]);
  if (next < 0) return null;
  return (
    <Panel title={tx("dashboard.ishga_tushirish")} flush action={<span className="text-[0.875rem] text-ink-3">{steps.filter((s) => s[3]).length} {rich("dashboard.bajarildi", { 0: steps.length })}</span>}>
      <ol className="divide-y divide-line">{steps.map(([t, x, to, ok], i) => (
        <li key={t} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3"><span className={cx("grid size-7 shrink-0 place-items-center rounded-full font-label text-[1rem] font-bold", ok ? "bg-green text-midnight" : i === next ? "bg-action text-white" : "bg-raised text-ink-2")}>{ok ? <Check size={16} aria-label={tx("dashboard.bajarilgan")} /> : i + 1}</span><span className="min-w-0 flex-1 basis-52"><span className={cx("block font-medium", ok && "text-ink-3")}>{t}</span>{!ok && <span className="block text-[0.875rem] text-ink-3">{x}</span>}</span>{!ok && <LinkButton small v={i === next ? "primary" : "secondary"} to={to}>{tx("common.ochish")}</LinkButton>}</li>))}</ol>
    </Panel>
  );
}

/** Bitta asosiy raqam. Bosilsa, shu raqam qayerdan chiqqani ochiladi. */
function Kpi({ label, value, of, sub, to, alert }: { label: string; value: React.ReactNode; of?: React.ReactNode; sub: React.ReactNode; to: string; alert?: boolean }) {
  return (
    <Link to={to} className="min-w-0 rounded-panel border border-line bg-panel px-4 py-4 hover:border-line-2">
      <span className="block text-[0.875rem] text-ink-2">{label}</span>
      <span className="num mt-2 block truncate text-[2.25rem]">{value}{of !== undefined && <span className="text-[1.25rem] text-ink-3"> / {of}</span>}</span>
      <span className={cx("mt-1.5 block text-[0.875rem]", alert ? "text-orange-dark" : "text-ink-3")}>{sub}</span>
    </Link>
  );
}

const More = ({ to, children }: { to: string; children: React.ReactNode }) => <Link className="link text-[0.875rem]" to={to}>{children}</Link>;

function Highlights({ xs }: { xs: NonNullable<Dashboard["incidents"]>["highlights"] }) {
  const { can } = useAuth();
  return (
    <Panel title={tx("dashboard.songgi_hodisalar")} flush action={<More to="/hodisalar">{tx("common.barchasi")}</More>}>
      {xs.length === 0 ? <Empty title={tx("dashboard.hali_hodisa_yoq")} action={can("cameras.manage") && <LinkButton to="/kameralar">{tx("dashboard.kamera_ulash")}</LinkButton>}>{tx("dashboard.kamera_ulanib_tekshiruv_talab_qiladigan")}</Empty> : (
        <ul className="divide-y divide-line">{xs.map((e) => (
          <li key={e.id}><Link to={`/hodisalar/${e.id}`} className="flex items-center gap-3.5 px-4 py-3 hover:bg-raised">
            {(e.media || e.image_id) && <Shot e={e} className="w-24 sm:w-28" />}
            <span className="min-w-0 flex-1"><span className="flex items-center gap-2"><span className={cx("size-2 shrink-0 rounded-full", e.severity === "critical" ? "bg-orange" : "bg-amber")} title={SEVERITY[e.severity].text} /><span className="line-clamp-2 font-medium">{e.title}</span></span><span className="mt-0.5 block text-[0.875rem] text-ink-3">{e.camera}, {when(e.occurred_at)}</span></span>
            <span className="flex shrink-0 flex-col items-end gap-1"><Badge of={EVENT_STATUS} k={e.status} />{e.source === "demo" && <ModeTag mode="demo" className="!text-[0.75rem]" />}</span>
          </Link></li>))}</ul>)}
    </Panel>
  );
}

/** Oxirgi AI hisobotning ikki-uch qatorli xulosasi. */
function LatestReport() {
  const q = useQuery({ queryKey: ["ai-reports", "summary"], queryFn: () => api.get<RepSummary>("/reports/summary"), refetchInterval: 60_000 }), s = q.data;
  if (!s) return null;
  const r = s.latest.daily ?? s.latest.weekly ?? s.latest.monthly, n = s.next[0];
  return (
    <Panel title={tx("common.ai_hisobot")} action={r && <More to={`/ai-hisobotlar/${r.id}`}>{tx("dashboard.full")}</More>}>
      {r ? <><p className="text-[0.875rem] text-ink-3">{r.title}</p><p className="mt-1 line-clamp-3 max-w-[72ch] text-[1.0625rem]">{r.headline}</p></> : <p className="text-ink-2">{rich("dashboard.birinchi_hisobot_ozi_tuziladi", { 0: n ? when(n.next_run_at) : tx("dashboard.jadval_yoqilganda") })}</p>}
    </Panel>
  );
}

/** Bugungi davomat halqasi: o'z vaqtida, kechikkan, kelmagan. Raqamlar yonida yozilgan, ma'no faqat rangda emas. */
function Attendance({ a }: { a: NonNullable<Dashboard["attendance"]> }) {
  const parts: [string, number, string, string][] = [[tx("dashboard.came"), Math.max(0, a.today - a.late), "var(--color-green)", "/davomat"], [tx("dashboard.was_late"), a.late, "var(--color-amber)", "/davomat?tab=tarix&late=true"], [tx("common.kelmagan"), a.absent, "var(--color-orange)", "/davomat"]];
  const all = parts.reduce((x, p) => x + p[1], 0), R = 42, C = 2 * Math.PI * R, gap = parts.filter((p) => p[1]).length > 1 ? 3 : 0;
  let at = 0;
  return (
    <Panel title={tx("dashboard.today_att")} action={<More to="/davomat">{tx("common.batafsil")}</More>}>
      <div className="flex items-center gap-5">
        <svg viewBox="0 0 100 100" className="size-28 shrink-0" role="img" aria-label={parts.map(([t, v]) => `${t}: ${v}`).join(", ")}>
          <circle cx="50" cy="50" r={R} fill="none" stroke="var(--color-raised)" strokeWidth="11" />
          {all > 0 && parts.map(([t, v, c]) => { if (!v) return null; const len = (v / all) * C, o = at; at += len; return <circle key={t} cx="50" cy="50" r={R} fill="none" stroke={c} strokeWidth="11" strokeDasharray={`${Math.max(1, len - gap)} ${C}`} strokeDashoffset={-o} transform="rotate(-90 50 50)" />; })}
          <text x="50" y="58" textAnchor="middle" className="num" fill="var(--color-ink)" fontSize="26">{a.today}</text>
        </svg>
        <ul className="min-w-0 flex-1 space-y-1">{parts.map(([t, v, c, to]) => <li key={t}><Link to={to} className="flex items-center gap-2.5 rounded-ctl px-1.5 py-1 hover:bg-raised"><span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: c }} /><span className="flex-1 text-ink-2">{t}</span><span className="num text-[1.25rem]">{v}</span></Link></li>)}</ul>
      </div>
      {a.waiting > 0 && <p className="mt-3 text-[0.8125rem] text-ink-3">{tx("dashboard.waiting", { 0: a.waiting })}</p>}
      {a.pending > 0 && <p className="mt-3 text-[0.875rem]"><Link className="link" to="/davomat?tab=tarix&verification=pending">{tx("dashboard.to_confirm", { 0: a.pending })}</Link></p>}
    </Panel>
  );
}

function Quick() {
  const { can } = useAuth();
  const xs = ([["/ai-hisobotlar?tuzish=1", tx("dashboard.q_report"), FileText, "reports.view"], ["/arxiv", tx("common.video_arxiv"), Film, "evidence.view"], ["/telegram", tx("dashboard.q_tg"), Send, "integrations.view"]] as [string, string, typeof Film, string][]).filter((x) => can(x[3]));
  return xs.length > 0 && <Panel title={tx("dashboard.quick")} flush><ul className="divide-y divide-line">{xs.map(([to, t, I]) => <li key={to}><Link to={to} className="flex min-h-12 items-center gap-3 px-4 py-2.5 hover:bg-raised"><I size={18} className="text-ink-3" /><span className="flex-1 font-medium">{t}</span><ChevronRight size={18} className="text-ink-3" /></Link></li>)}</ul></Panel>;
}

export default function OverviewPage() {
  const { can } = useAuth(), me = useMe();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 15_000 });
  return (
    <>
      <PageHead title={tx("common.umumiy_korinish")} text={me.org.name}>
        {can("cameras.view") && <LinkButton v="primary" to="/monitoring">{tx("common.jonli_monitoring")}</LinkButton>}
      </PageHead>
      <Query q={q} rows={8}>
        {(d) => {
          const { incidents: inc, attendance: att, cameras: cam, month_pay: mp } = d, t = todayISO(), month = mp && tx("format.months").split(",")[Number(mp.month.slice(5)) - 1];
          return (
            <div className="space-y-4">
              {d.alerts.failed_notifications > 0 && <Notice tone="orange" action={<LinkButton small to="/telegram">{tx("common.korish")}</LinkButton>}>{rich("dashboard.songgi_7_kunda_ta_telegram", { 0: d.alerts.failed_notifications })}</Notice>}
              {d.alerts.bot && <Notice tone="orange" action={<LinkButton small to="/telegram">{tx("common.korish")}</LinkButton>}>{d.alerts.bot === "offline" ? tx("dashboard.telegram_bot_ishlamayapti_u_yoqilmaguncha") : tx("dashboard.bot_telegramga_ulana_olmayapti_xabarlar")}</Notice>}
              {!d.alerts.bot && d.alerts.delayed_notifications > 0 && <Notice tone="amber" action={<LinkButton small to="/telegram">{tx("common.korish")}</LinkButton>}>{rich("dashboard.ta_telegram_xabari_5_daqiqadan", { 0: d.alerts.delayed_notifications })}</Notice>}
              {d.alerts.rejected_events > 0 && <Notice tone="orange" action={<LinkButton small to="/telegram">{tx("dashboard.sababi")}</LinkButton>}>{rich("dashboard.ta_hodisa_saytga_yozilmadi_ular", { 0: d.alerts.rejected_events })}</Notice>}
              {cam && cam.failures > 0 && <Notice tone="orange" action={<LinkButton small to="/kameralar">{tx("common.kameralar")}</LinkButton>}>{rich("dashboard.ta_kamera_ishlamayapti_bu_paytda", { 0: cam.failures })}</Notice>}
              {!me.org.is_demo && can("org.manage") && <Start d={d} />}
              <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4" role="group" aria-label={tx("common.asosiy_korsatkichlar")}>
                {att && <Kpi label={tx("dashboard.hozir_ishda")} value={att.working_now} of={d.employees?.total} sub={att.late > 0 ? tx("dashboard.n_late", { 0: att.late }) : tx("dashboard.none_late")} to="/davomat" />}
                {cam && <Kpi label={cam.demo ? tx("dashboard.ishlayotgan_kameralar") : tx("dashboard.onlayn_kameralar")} value={cam.online + cam.demo} of={cam.total} sub={cam.demo ? tx("dashboard.demo_manba_haqiqiy_emas") : cam.failures > 0 ? tx("dashboard.n_down", { 0: cam.failures }) : cam.never ? tx("dashboard.tasi_sozlanmagan", { 0: cam.never }) : tx("dashboard.all_up")} alert={cam.failures > 0} to="/kameralar" />}
                {inc && <Kpi label={tx("dashboard.today_viol")} value={inc.today} sub={inc.unresolved > 0 ? tx("dashboard.n_open", { 0: inc.unresolved }) : tx("dashboard.none_open")} alert={inc.critical_open > 0} to={`/hodisalar?date_from=${t}&date_to=${t}`} />}
                {mp && <Kpi label={tx("dashboard.fund", { 0: month })} value={<span title={som(mp.total)}>{group(mp.total)}</span>} sub={Number(mp.pending_days) > 0 ? tx("dashboard.fund_pending", { 0: days(mp.days), 1: days(mp.pending_days) }) : tx("dashboard.fund_days", { 0: days(mp.days) })} to="/ish-haqi" />}
              </div>
              <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,65fr)_minmax(0,35fr)]">
                <div className="min-w-0 space-y-4">{inc && <Highlights xs={inc.highlights} />}{can("reports.view") && <LatestReport />}</div>
                <div className="min-w-0 space-y-4">{att && <Attendance a={att} />}<Quick /></div>
              </div>
            </div>
          );
        }}
      </Query>
    </>
  );
}
