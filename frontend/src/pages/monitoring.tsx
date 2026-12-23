import { rich, tx } from "../lib/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Car, FlaskConical, HardHat, PersonStanding, ScanLine, ShieldAlert, Siren, SquareDashedMousePointer, Video, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { API, api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { ago, time, timeS } from "../lib/format";
import { useCameras, useFilters } from "../lib/hooks";
import { SEVERITY } from "../lib/labels";
import type { AiState, Camera, Cue, EventCard, Monitoring } from "../lib/types";
import { Badge, Button, cx, Empty, LinkButton, Notice, Panel, Query, useAct } from "../ui";
import { DemoPlayer, LivePlayer, media, ModeTag, Shot, type PlayerHandle, type Sim } from "../ui/vision";

const ICON: Record<string, LucideIcon> = { zone_breach: ShieldAlert, person_appeared: PersonStanding, vehicle_detected: Car, ppe_violation: HardHat, fall_detected: Siren };
const newSession = () => crypto.randomUUID().replaceAll("-", "").slice(0, 20);
const SCENARIOS: [string, string][] = [["ppe_helmet", tx("monitoring.kaska_yoq")], ["ppe_vest", tx("monitoring.jilet_yoq")], ["ppe_gear", tx("monitoring.toliq_himoyasiz")], ["fall", tx("monitoring.yiqilish")], ["posture", tx("monitoring.gayrioddiy_holat")]];

export default function MonitoringPage() {
  const { can } = useAuth(), me = useMe(), f = useFilters(), qc = useQueryClient(), cams = useCameras(true, 4_000), evidence = can("evidence.view");
  const q = useQuery({ queryKey: ["monitoring"], queryFn: () => api.get<Monitoring>("/monitoring"), refetchInterval: 3_000 });
  const [session, setSession] = useState(newSession), [sim, setSim] = useState<(Sim & { at: number }) | null>(null), player = useRef<PlayerHandle>(null), wait = useRef<number | null>(null);
  const list = useMemo(() => (cams.data ?? []).filter((c) => c.is_active && (!f.get("ombor") || c.warehouse_id === f.get("ombor"))), [cams.data, f.get("ombor")]);
  const cam = list.find((c) => c.id === f.get("kamera")) ?? list.find((c) => c.mode === "live" || c.mode === "demo") ?? list[0];
  const cues = useQuery({ queryKey: ["cues", cam?.id], queryFn: () => api.get<{ cues: Cue[]; tracks: number[] }>(`/demo/cameras/${cam!.id}/cues`), enabled: !!cam?.media && evidence });
  const refresh = () => ["monitoring", "alerts", "dashboard", "events"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  // Video aniqlash lahzasiga yetdi: server shu lahzani joriy zona va haqiqiy qutidan qayta tekshirib, hodisa yozadi
  const cue = (c: Cue) => void api.post("/demo/cue", { camera_id: cam!.id, cue_id: c.id, session }).then(refresh, () => {});
  const show = (e: EventCard, play = true) => {
    const target = list.find((c) => c.id === e.camera_id) ?? cams.data?.find((c) => c.id === e.camera_id);
    if (!target || !e.media) return;
    setSim(e.is_simulated ? { track: e.track_id, label: e.title.toLowerCase(), severity: e.severity, at: e.media.at } : null);
    const at = Math.max(0, e.media.at - 1.2);
    if (target.id === cam?.id) player.current?.seek(at, play); else { wait.current = at; f.set({ kamera: target.id, ombor: null }); }
  };
  useEffect(() => { if (wait.current !== null) { const at = wait.current; wait.current = null; const t = setTimeout(() => player.current?.seek(at, true), 350); return () => clearTimeout(t); } }, [cam?.id]);
  const run = useAct((scenario: string) => api.post<EventCard>("/demo/event", { scenario }), { ok: (e) => tx("monitoring.demo_hodisa_yaratildi", { 0: e.title, 1: e.number }), done: (e) => { refresh(); show(e); } });
  const houses = [...new Map((cams.data ?? []).filter((c) => c.warehouse_id).map((c) => [c.warehouse_id!, c.warehouse!])).entries()];
  return (
    <>
      <header className="mb-4 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div><h1>{tx("common.jonli_monitoring")}</h1><p className="mt-1 text-ink-2">{me.org.is_demo ? tx("monitoring.demo_videolar_ustida_haqiqiy_odam") : tx("monitoring.kameralar_aniqlashlar_va_signallar_bitta")}</p></div>
        <div className="flex flex-wrap items-center gap-2">
          {houses.length > 1 && <select className="ctl !w-auto" aria-label={tx("common.ombor")} value={f.get("ombor")} onChange={(e) => f.set({ ombor: e.target.value, kamera: null })}><option value="">{tx("common.barcha_omborlar")}</option>{houses.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}
          {list.length > 0 && <select className="ctl !w-auto" aria-label={tx("common.kamera")} value={cam?.id ?? ""} onChange={(e) => f.set({ kamera: e.target.value })}>{list.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>}
          <Clock />{cam && <ModeTag mode={cam.mode} className="!px-2.5 !py-1.5 !text-[1rem]" />}
        </div>
      </header>
      <Query q={cams} rows={8}>{() => !cam ? <Panel><Empty title={tx("common.kamera_qoshilmagan")} action={can("cameras.manage") && <LinkButton v="primary" to="/kameralar">{tx("common.kamera_qoshish")}</LinkButton>}>{tx("monitoring.kamera_ulangach_tasvir_aniqlashlar_va")}</Empty></Panel> : (
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_352px]">
          <div className="min-w-0 space-y-4">
            <section aria-label={tx("monitoring.asosiy_ekran")} data-theme="dark" className="overflow-hidden rounded-panel border border-line bg-midnight">
              {!evidence ? <NoVideo text={tx("monitoring.kamera_tasvirini_korishga_ruxsatingiz_yoq")} /> :
                cam.media ? <DemoPlayer key={cam.id} handle={player} mediaKey={cam.media.key} allowed={cues.data?.tracks} zones={cam.zones} cues={cues.data?.cues ?? []} sim={sim} autoPlay onCue={cue} onRestart={() => { setSession(newSession()); setSim(null); }} badge={<Ident cam={cam} />} /> :
                cam.mode === "live" || cam.mode === "connecting" ? <LivePlayer key={cam.id} id={cam.id} zones={cam.zones} badge={<Ident cam={cam} />} /> :
                <NoVideo text={cam.mode === "not_configured" ? tx("monitoring.bu_kamera_hali_ulanmagan") : tx("monitoring.kamera_bilan_aloqa_yoq_oxirgi", { 0: ago(cam.last_heartbeat_at) })} action={<LinkButton small to="/kameralar">{tx("monitoring.kameralar_bolimi")}</LinkButton>} snapshot={cam.snapshot_at ? `${API}/cameras/${cam.id}/snapshot` : undefined} />}
              <Strip list={list} cam={cam} evidence={evidence} onPick={(id) => { setSim(null); f.set({ kamera: id }); }} />
            </section>
            {me.org.is_demo && can("events.review") && <section aria-label={tx("common.demo_ssenariylar")} className="flex flex-wrap items-center gap-2 rounded-panel border border-dashed border-amber/50 bg-amber-soft px-4 py-3">
              <span className="mr-2 flex items-center gap-2 font-medium"><FlaskConical size={18} className="text-amber-dark" />{tx("common.simulyatsiya")}</span>
              {SCENARIOS.map(([k, t]) => <Button key={k} small busy={run.isPending && run.variables === k} disabled={run.isPending} onClick={() => run.mutate(k)}>{t}</Button>)}
              <p className="w-full text-[0.875rem] text-ink-2">{tx("monitoring.himoya_vositasi_va_yiqilish_uchun")}</p>
            </section>}
            {q.data && <Insights d={q.data} cams={cams.data ?? []} />}
            {q.data && <Ai xs={q.data.ai} />}
          </div>
          <Query q={q} rows={10}>{(d) => <Stream xs={d.alerts} cams={cams.data ?? []} evidence={evidence} onShow={show} />}</Query>
        </div>)}
      </Query>
    </>
  );
}

function Clock() {
  const [n, setN] = useState(() => new Date().toISOString());
  useEffect(() => { const t = setInterval(() => setN(new Date().toISOString()), 1000); return () => clearInterval(t); }, []);
  return <time className="num min-w-[5.2ch] px-1 text-[1.5rem] tabular-nums" aria-label={tx("monitoring.toshkent_vaqti")}>{timeS(n)}</time>;
}
const Ident = ({ cam }: { cam: Camera }) => <div className="pointer-events-none absolute top-2 left-2 flex max-w-[80%] items-center gap-2 rounded-[4px] bg-midnight/80 py-1 pr-2.5 pl-1 text-[0.8125rem]"><ModeTag mode={cam.mode} /><span className="truncate"><b className="font-medium">{cam.code}</b> {cam.name}</span></div>;

function NoVideo({ text, action, snapshot }: { text: string; action?: React.ReactNode; snapshot?: string }) {
  return <div className="relative grid aspect-video place-items-center">{snapshot && <img src={snapshot} alt={tx("monitoring.oxirgi_saqlangan_kadr")} className="absolute inset-0 size-full object-contain opacity-25" />}<div className="relative px-6 text-center"><Video size={30} className="mx-auto mb-2 text-ink-3" /><p className="mb-3 text-ink-2">{text}</p>{action}</div></div>;
}

function Strip({ list, cam, evidence, onPick }: { list: Camera[]; cam: Camera; evidence: boolean; onPick: (id: string) => void }) {
  return (
    <ul className="flex gap-2 overflow-x-auto border-t border-line bg-navy p-2" aria-label={tx("common.kameralar")}>
      {list.map((c) => { const src = !evidence ? null : c.media ? media(c.media.key, c.media.duration / 3) : c.snapshot_at ? `${API}/cameras/${c.id}/snapshot?t=${encodeURIComponent(c.snapshot_at)}` : null; return (
        <li key={c.id} className="shrink-0">
          <button type="button" aria-pressed={c.id === cam.id} onClick={() => onPick(c.id)} className={cx("block w-40 overflow-hidden rounded-ctl border-2 text-left", c.id === cam.id ? "border-blue" : "border-transparent hover:border-line-2")}>
            <span className="relative block aspect-video bg-midnight">{src ? <img src={src} alt="" className={cx("size-full object-cover", c.mode === "offline" && "opacity-40")} /> : <Video size={18} className="absolute inset-0 m-auto text-ink-3" />}<ModeTag mode={c.mode} className="absolute top-1 left-1 !text-[0.75rem]" />{c.zones.some((z) => z.is_active) && <SquareDashedMousePointer size={16} aria-label={tx("monitoring.zonasi_bor")} className="absolute right-1 bottom-1 rounded-sm bg-midnight/80 p-0.5 text-orange-dark" />}</span>
            <span className="block truncate bg-panel px-2 py-1.5 text-[0.8125rem]">{c.name}</span>
          </button>
        </li>); })}
    </ul>
  );
}

const TONE: Record<string, string> = { critical: "bg-orange", warning: "bg-amber", info: "bg-line-2" };
const FILTER: [string, string][] = [["", tx("common.hammasi")], ["zone_breach", tx("common.zona")], ["vehicle_detected", tx("common.transport_2")], ["person_appeared", tx("common.odam_2")], ["xavfsizlik", tx("monitoring.xavfsizlik")]];
function Stream({ xs, cams, evidence, onShow }: { xs: EventCard[]; cams: Camera[]; evidence: boolean; onShow: (e: EventCard) => void }) {
  const [k, setK] = useState(""), seen = useRef<Set<string> | null>(null), live = new Set(cams.filter((c) => c.source === "real").map((c) => c.id));
  const fresh = new Set(seen.current ? xs.filter((e) => !seen.current!.has(e.id)).map((e) => e.id) : []);
  useEffect(() => { const t = setTimeout(() => { seen.current = new Set(xs.map((e) => e.id)); }, seen.current ? 2500 : 0); return () => clearTimeout(t); }, [xs]);
  const rows = xs.filter((e) => !k || (k === "xavfsizlik" ? e.is_simulated : e.category === k));
  return (
    <section aria-label={tx("monitoring.jonli_signallar")} className="flex flex-col overflow-hidden rounded-panel border border-line bg-panel xl:sticky xl:top-20 xl:max-h-[calc(100dvh-6rem)]">
      <div className="border-b border-line px-4 pt-3 pb-2"><h2 className="mb-2">{tx("monitoring.jonli_signallar")}</h2>
        <div role="group" aria-label={tx("monitoring.signal_turi")} className="-mx-1.5 flex flex-wrap gap-0.5">{FILTER.map(([v, t]) => <button key={v} type="button" aria-pressed={k === v} onClick={() => setK(v)} className={cx("min-h-8 rounded-ctl px-2 text-[0.8125rem]", k === v ? "bg-raised font-medium text-ink" : "text-ink-3 hover:text-ink")}>{t}</button>)}</div></div>
      {rows.length === 0 ? <Empty title={tx("monitoring.signal_yoq")}>{tx("monitoring.yangi_aniqlash_shu_yerda_darrov")}</Empty> : <ol aria-live="polite" className="min-h-0 divide-y divide-line overflow-y-auto max-xl:max-h-[560px]">
        {rows.map((e) => { const I = ICON[e.category] ?? ScanLine; return (
          <li key={e.id} data-event={e.id} className={cx("relative flex gap-3 py-3 pr-3 pl-4 transition-colors duration-700", fresh.has(e.id) ? "bg-blue-soft" : "hover:bg-raised")}>
            <span className={cx("absolute inset-y-0 left-0 w-[3px]", TONE[e.severity])} />
            {evidence && <Shot e={e} className="w-[92px] self-start" />}
            <div className="min-w-0 flex-1">
              <Link to={`/hodisalar/${e.id}`} className="flex items-start gap-1.5 leading-snug font-medium hover:underline"><I size={16} className="mt-0.5 shrink-0 text-ink-3" /><span>{e.title}</span></Link>
              <p className="mt-0.5 truncate text-[0.8125rem] text-ink-2">{e.camera}{e.zone && `, ${e.zone}`}</p>
              <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink-3"><time>{timeS(e.occurred_at)}</time>{e.severity !== "info" && <Badge of={SEVERITY} k={e.severity} />}<ModeTag mode={e.camera_id && live.has(e.camera_id) ? "live" : "demo"} className="!text-[0.75rem]" />{e.is_simulated && <span>{tx("monitoring.simulyatsiya_hodisasi")}</span>}{e.confidence != null && <span title={tx("monitoring.model_shu_qutiga_bergan_ball")}>{rich("monitoring.ishonch", { 0: e.confidence.toFixed(2).replace(".", ",") })}</span>}</p>
              {evidence && e.media && <button type="button" onClick={() => onShow(e)} className="link mt-1 text-[0.8125rem]">{tx("monitoring.videoda_korish")}</button>}
            </div>
          </li>); })}
      </ol>}
      <Link to="/hodisalar?scope=all" className="border-t border-line px-4 py-2.5 text-center text-[0.875rem] text-link hover:bg-raised">{tx("common.butun_jurnal")}</Link>
    </section>
  );
}

/** Kun bo'yi soatlik ustunlar. Hozirgi soatdan keyingisi bo'sh: kelajak uchun qiymat yo'q. */
function Spark({ hours, color }: { hours: number[]; color: string }) {
  const top = Math.max(1, ...hours), now = Number(time(new Date().toISOString()).slice(0, 2));
  return <svg viewBox="0 0 96 26" preserveAspectRatio="none" className="mt-2 h-7 w-full" aria-hidden="true">{hours.map((v, i) => <rect key={i} x={i * 4 + 0.5} width="3" rx="0.8" y={v ? 26 - (v / top) * 25 : 24.6} height={v ? (v / top) * 25 : 1.4} fill={v ? color : i <= now ? "var(--color-line-2)" : "var(--color-line)"} />)}</svg>;
}
function Insights({ d, cams }: { d: Monitoring; cams: Camera[] }) {
  const i = d.insights, act = cams.filter((c) => c.is_active), up = act.filter((c) => c.mode === "live" || c.mode === "connecting" || c.mode === "demo").length, demo = act.some((c) => c.mode === "demo");
  const xs: [string, number, string, number[] | null, string, string][] = [
    [tx("common.odam_2"), i.people.value, tx("monitoring.bugun_qaydlar_yigindisi"), i.people.hours, "var(--color-person)", "/hodisalar?scope=all&category=person_appeared"], [tx("common.transport_2"), i.vehicles.value, tx("format.today"), i.vehicles.hours, "var(--color-vehicle)", "/hodisalar?scope=all&category=vehicle_detected"],
    [tx("common.zona_buzilishi"), i.zone.value, tx("format.today"), i.zone.hours, "var(--color-orange)", "/hodisalar?scope=all&category=zone_breach"], [tx("monitoring.xavfsizlik"), i.safety.value, tx("monitoring.bugun_simulyatsiya"), i.safety.hours, "var(--color-amber)", "/hodisalar?scope=all&category=ppe_violation"],
    [tx("monitoring.faol_kameralar"), up, tx("monitoring.tadan", { 0: act.length, 1: demo ? tx("monitoring.demo_manba") : "" }), null, "", "/kameralar"], [tx("monitoring.ochiq_hodisalar"), i.open_incidents.value, tx("common.qaror_kutmoqda"), null, "", "/hodisalar?status=new&status=under_review"],
  ];
  return <section aria-label={tx("monitoring.bugungi_korsatkichlar")} className="grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line md:grid-cols-3 2xl:grid-cols-6">{xs.map(([t, v, s, h, c, to]) => <Link key={t} to={to} className="bg-panel px-4 py-3 hover:bg-raised"><p className="text-[0.875rem] text-ink-2">{t}</p><p className="num mt-1 text-[1.875rem]" data-metric={t}>{v}</p>{h ? <Spark hours={h} color={c} /> : null}<p className="mt-1 text-[0.8125rem] text-ink-3">{s}</p></Link>)}</section>;
}

const AI: Record<string, [string, string]> = {
  running: [tx("monitoring.ishlayapti"), "bg-green"], demo_footage: [tx("monitoring.demo_videoda"), "bg-blue"], idle: [tx("monitoring.kutmoqda"), "bg-line-2"], off: [tx("common.ochirilgan"), "bg-line-2"], unsupported: [tx("monitoring.model_qollamaydi"), "bg-orange"], simulated: [tx("common.simulyatsiya"), "bg-amber"], not_available: [tx("monitoring.mavjud_emas"), "bg-line-2"],
};
function Ai({ xs }: { xs: AiState[] }) {
  return (
    <Panel title={tx("monitoring.ai_holati")} flush>
      <ul className="grid gap-px bg-line sm:grid-cols-2 2xl:grid-cols-3">{xs.map((x) => { const [t, dot] = AI[x.state]; return (
        <li key={x.key} className="bg-panel px-4 py-3">
          <div className="flex items-center justify-between gap-3"><p className="font-medium">{x.title}</p><span className="flex shrink-0 items-center gap-1.5 text-[0.8125rem] text-ink-2"><span className={cx("size-2 rounded-full", dot)} />{t}</span></div>
          <p className="mt-1 text-[0.875rem] text-ink-3">{x.text}{x.fps != null && tx("monitoring.kadr_s", { 0: String(x.fps).replace(".", ",") })}</p>{x.model && x.kind === "real" && <p className="text-[0.8125rem] text-ink-3">{rich("monitoring.model", { 0: x.model })}</p>}{x.last_inference_at && <p className="text-[0.8125rem] text-ink-3">{rich("monitoring.oxirgi_tahlil", { 0: ago(x.last_inference_at) })}</p>}
        </li>); })}</ul>
      <div className="border-t border-line px-4 py-3"><Notice tone="gray">{tx("monitoring.aniqlik_foizi_korsatilmaydi_chunki_u")}</Notice></div>
    </Panel>
  );
}
