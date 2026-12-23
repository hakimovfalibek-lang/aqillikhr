import { rich, tx } from "../lib/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronRight, CircleHelp, Eye, ImageOff, RefreshCw, RotateCcw, X } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { API, api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { dateTime, group, time, timeS, when } from "../lib/format";
import { CONFIRMED_KIND, CRITERIA, OBJECT, DOC_TYPE, EVENT_STATUS, HISTORY, NOTIF, RECON, SEVERITY } from "../lib/labels";
import type { CameraZone, Cue, EventFull } from "../lib/types";
import { Badge, Button, cx, Dialog, Facts, Field, Form, Notice, nul, PageHead, Panel, Query, useAct, useUI, Tbl } from "../ui";
import { about, DownloadButton } from "../ui/download";
import { ImpactPanel } from "../ui/impact";
import { DemoPlayer, ModeTag, type PlayerHandle } from "../ui/vision";

const ACT: Record<string, { label: string; title: string; hint: string; v: "primary" | "secondary" | "danger" }> = {
  under_review: { label: tx("event.tekshiruvga_olish"), title: tx("event.tekshiruvga_olish"), hint: tx("event.masul_belgilanmagan_bolsa_hodisa_sizga"), v: "primary" },
  confirmed: { label: tx("common.tasdiqlash"), title: tx("event.hodisani_tasdiqlash"), hint: tx("event.nima_tekshirilgani_va_xulosani_yozing"), v: "secondary" },
  false_positive: { label: tx("common.notogri_signal"), title: tx("event.notogri_signal_deb_belgilash"), hint: tx("event.nega_signal_notogri_ekanini_yozing"), v: "secondary" },
  resolved: { label: tx("common.yopish"), title: tx("event.hodisani_yopish"), hint: tx("event.hammasi_joyida_bolsa_yoki_masala"), v: "secondary" },
};

/** Demo dalil: hodisa yozilgan aynan o'sha video va soniya. Qutilar shu kadrdagi model natijasi. */
function DemoEvidence({ e }: { e: EventFull }) {
  const { can } = useAuth(), h = useRef<PlayerHandle>(null), at = e.media!.at, z = e.zone_rule;
  const cues: Cue[] = z && e.track_id != null ? [{ id: "x", type: "zone", t: Math.max(0, at - 0.2), track: e.track_id, object: e.object_type ?? "person", confidence: 0, box: [0, 0, 0, 0], zone_id: z.id, zone: z.name, direction: "enter" }] : [];
  return (
    <section aria-label={tx("event.dalil")} data-media={`${e.media!.key}@${at}`} data-track={e.track_id ?? ""} data-theme="dark" className="overflow-hidden rounded-panel border border-line bg-midnight">
      <DemoPlayer handle={h} mediaKey={e.media!.key} start={at} stopAt={at + 6} loop={false} zones={z ? [{ ...z, is_active: true } as CameraZone] : []} cues={cues} sim={e.is_simulated ? { track: e.track_id, label: e.title.toLowerCase(), severity: e.severity, at } : null}
        badge={<span className="pointer-events-none absolute top-2 left-2 flex items-center gap-2 rounded-[4px] bg-midnight/80 py-1 pr-2.5 pl-1 text-[0.8125rem]"><ModeTag mode="demo" />{e.is_simulated ? tx("event.simulyatsiya_model_tahlil_qilmagan") : e.category === "goods_movement" ? tx("event.demo_video_miqdor_namuna_skanerdan") : tx("event.demo_video_haqiqiy_model_natijasi")}</span>} />
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-[0.875rem] text-ink-2"><span>{rich("event.videoning_soniyasi", { 0: e.camera, 1: at.toFixed(1).replace(".", ",") })}</span><span className="flex flex-wrap gap-2">{can("evidence.view") && <DownloadButton small path={`/archive/events/${e.id}/download`} label={tx("download.demo")} />}<Button small onClick={() => h.current?.seek(at)}><RotateCcw size={15} />{tx("event.hodisa_lahzasi")}</Button><Button small onClick={() => h.current?.seek(Math.max(0, at - 3), true)}>{tx("event.3_soniya_oldindan_korish")}</Button></span></div>
    </section>
  );
}

/** Dalildan qarorgacha bo'lgan zanjir: har bo'g'in o'z bo'limiga olib boradi. */
function Chain({ e }: { e: EventFull }) {
  const kinds = e.evidence, conf = e.ai_confidence !== null ? tx("event.ishonch", { 0: e.ai_confidence.toFixed(2).replace(".", ",") }) : "";
  const xs: [string, string, string, boolean][] = [
    [tx("event.kamera_dalili"), kinds.length ? kinds.map((k) => (k === "video" ? tx("common.video_word") : tx("common.image_word"))).join(` ${tx("common.and")} `) : tx("event.biriktirilmagan"), "dalil", kinds.length > 0],
    [tx("common.aniqlash"), e.is_simulated ? tx("event.demo_simulyatsiya") : e.object_type ? `${OBJECT[e.object_type] ?? e.object_type}${e.track_id != null ? ` №${e.track_id}` : ""}${conf}` : e.category === "goods_movement" ? tx("event.skaner_malumoti") : tx("event.obyekt_yuborilmagan"), "aniqlash", !!e.object_type && !e.is_simulated],
    [tx("common.smena"), e.on_duty.length ? tx("event.xodim_ishda_bolgan", { 0: e.on_duty.length }) : tx("event.hech_kim_qayd_etilmagan"), "smena", e.on_duty.length > 0], [tx("event.1c_hujjat"), RECON[e.recon.status].text.toLowerCase(), "hujjat", e.recon.status === "matched"],
    [tx("common.menejer_qarori"), EVENT_STATUS[e.status].text.toLowerCase(), "qaror", e.status !== "new" && e.status !== "under_review"],
  ];
  return <nav aria-label={tx("event.hodisa_zanjiri")} className="mb-4 overflow-x-auto rounded-panel border border-line bg-panel"><ol className="flex min-w-[760px]">{xs.map(([t, d, id, ok], i) => <li key={id} className="relative flex-1"><a href={`#${id}`} className="block h-full px-4 py-3 hover:bg-raised"><span className="flex items-center gap-2 text-[0.8125rem] text-ink-3"><span className={cx("size-2 rounded-full", ok ? "bg-green" : "bg-line-2")} />{t}</span><span className="mt-0.5 block font-medium first-letter:uppercase">{d}</span></a>{i < xs.length - 1 && <ChevronRight size={18} className="absolute top-1/2 -right-2.5 z-[1] -translate-y-1/2 rounded-full bg-panel text-ink-3" />}</li>)}</ol></nav>;
}

function Evidence({ e }: { e: EventFull }) {
  const [i, setI] = useState(0), [broken, setBroken] = useState<Record<string, boolean>>({});
  const items = [...e.evidence_items].filter((x) => !x.purged).sort((a) => (a.kind === "video" ? -1 : 1)), x = items[Math.min(i, items.length - 1)];
  const url = x && `${API}/events/${e.id}/evidence/${x.id}`;
  return (
    <section aria-label={tx("event.dalil")} data-theme="dark" className="overflow-hidden rounded-panel bg-midnight text-white">
      <div className="relative grid aspect-video place-items-center">
        {x && !broken[x.id] ? (
          <>
            {x.kind === "video" ? <video key={x.id} controls playsInline preload="metadata" className="size-full object-contain" src={url} onError={() => setBroken({ ...broken, [x.id]: true })} /> : <img key={x.id} src={url} alt={tx("event.kadri", { 0: e.camera, 1: dateTime(e.occurred_at) })} className="size-full object-contain" onError={() => setBroken({ ...broken, [x.id]: true })} />}
          </>
        ) : (
          <div className="max-w-[380px] px-6 text-center text-ink-2"><ImageOff size={32} className="mx-auto mb-3" /><p className="font-semibold text-white">{x ? tx("event.faylni_ochib_bolmadi") : e.evidence_restricted ? tx("event.dalilni_korishga_ruxsatingiz_yoq") : e.evidence_items.length ? tx("event.saqlash_muddati_tugagan") : tx("event.bu_hodisaga_rasm_biriktirilmagan")}</p><p className="mt-1">{x ? tx("event.fayl_serverda_yoq_yoki_shikastlangan") : e.evidence_restricted ? tx("event.rasm_va_kliplarni_menejer_direktor") : e.evidence_items.length ? tx("event.fayl_saqlash_qoidasiga_kora_ochirilgan") : tx("event.kamera_yoki_qurilma_faqat_matn")}</p></div>
        )}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-navy-2 px-4 py-2.5 text-[0.875rem] text-ink-2">
        <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">{x?.is_demo && <b className="rounded bg-amber px-2 py-0.5 text-midnight">{tx("event.demo_haqiqiy_yozuv_emas")}</b>}{e.camera}, {dateTime(e.occurred_at)}{x && `, ${about(x)}`}</span>
        {x && <span className="flex flex-wrap gap-2"><DownloadButton small key={x.id} path={`/archive/${x.id}/download`} />{x.mime === "video/webm" && <DownloadButton small key={x.id + "mp4"} path={`/archive/${x.id}/download?format=mp4`} label="MP4" />}</span>}
        {items.length > 1 && <div className="flex gap-1">{items.map((y, n) => <button key={y.id} type="button" aria-pressed={y === x} onClick={() => setI(n)} className={cx("min-h-8 rounded-ctl px-3", y === x ? "bg-action text-white" : "hover:bg-navy-2")}>{y.kind === "video" ? tx("event.klip") : tx("common.rasm")}</button>)}</div>}
      </div>
    </section>
  );
}

const CRIT = { match: [Check, "text-green-dark", tx("common.match")], mismatch: [X, "text-orange-dark", tx("common.no_match")], unknown: [CircleHelp, "text-ink-3", tx("common.unknown_match")] } as const;

function Documents({ e, act }: { e: EventFull; act: (path: string, body: unknown, ok: string) => void }) {
  const { can } = useAuth(), r = e.recon, edit = can("events.review", "documents.view");
  return (
    <Panel id="hujjat" title={tx("common.hujjat_tekshiruvi")} action={<div className="flex flex-wrap items-center gap-2"><Badge of={RECON} k={r.status} />{edit && r.status !== "not_applicable" && <Button small onClick={() => act("recheck", {}, tx("common.hujjatlar_qayta_tekshirildi"))}><RefreshCw size={15} />{tx("event.qayta_tekshirish")}</Button>}</div>}>
      <p>{r.summary ?? tx("event.bu_turdagi_hodisa_hujjat_bilan")}</p>
      {!!r.missing?.length && <p className="mt-1 text-ink-2">{rich("event.kamera_malumotida_yetishmaydi", { 0: r.missing.join(", ") })}</p>}
      {e.document && <div className="mt-3"><Notice tone="green" action={edit && <Button small v="ghost" onClick={() => act("document", { document_id: null }, tx("event.hujjat_uzildi"))}>{tx("event.uzish")}</Button>}>{tx("event.biriktirilgan")} <Link className="link" to={`/hujjatlar?doc=${e.document.id}`}>{DOC_TYPE[e.document.doc_type]} №{e.document.number}</Link>, {when(e.document.doc_date)}</Notice></div>}
      {!!r.candidates?.length && (
        <div className="mt-4 overflow-x-auto"><Tbl>
          <thead><tr><th>{tx("event.nomzod_hujjat")}</th>{CRITERIA.map(([k, t]) => <th key={k} className="text-center">{t}</th>)}<th /></tr></thead>
          <tbody>{r.candidates.map((c) => (
            <tr key={c.document_id}><td className="whitespace-nowrap"><Link className="link" to={`/hujjatlar?doc=${c.document_id}`}>{DOC_TYPE[c.doc_type]} №{c.number}</Link><span className="block text-[0.875rem] text-ink-3">{c.has_time ? when(c.doc_date) : tx("event.vaqti_korsatilmagan")}{rich("event.dona", { 0: group(c.quantity) })}</span></td>
              {CRITERIA.map(([k, t]) => { const [I, col, txt] = CRIT[c.criteria[k]]; return <td key={k} className="text-center"><I size={18} className={cx("mx-auto", col)} aria-label={`${t}: ${txt}`} /></td>; })}
              <td className="text-right">{edit && e.document?.id !== c.document_id && <Button small onClick={() => act("document", { document_id: c.document_id }, tx("event.hujjat_biriktirildi"))}>{tx("event.biriktirish")}</Button>}</td></tr>))}</tbody>
        </Tbl></div>
      )}
    </Panel>
  );
}

function Decision({ e, reload }: { e: EventFull; reload: (x: EventFull) => void }) {
  const [to, setTo] = useState<string | null>(null), { toast } = useUI(), { can } = useAuth(), qc = useQueryClient();
  const people = useQuery({ queryKey: ["assignable"], queryFn: () => api.get<{ id: string; full_name: string; role_label: string }[]>("/users/assignable"), enabled: can("events.review"), staleTime: 60_000 });
  const assign = useAct((user_id: string | null) => api.post<EventFull>(`/events/${e.id}/assign`, { user_id }), { ok: tx("event.masul_yangilandi"), done: reload });
  const a = to ? ACT[to] : null;
  return (
    <Panel id="qaror" title={tx("event.qaror")} action={<Badge of={EVENT_STATUS} k={e.status} />}>
      {e.status === "confirmed" && e.confirmed_kind && <p className="mb-3 font-medium">{CONFIRMED_KIND[e.confirmed_kind]}</p>}
      {can("events.review") ? (
        <>
          <Field label={tx("common.masul")} name="assigned_to">{(p) => <select {...p} value={e.assigned_to ?? ""} disabled={assign.isPending} onChange={(x) => assign.mutate(x.target.value || null)}><option value="">{tx("common.belgilanmagan")}</option>{people.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.role_label})</option>)}{e.assigned_to && people.data && !people.data.some((u) => u.id === e.assigned_to) && <option value={e.assigned_to}>{e.assignee}</option>}</select>}</Field>
          <div className="mt-4 grid gap-2">{["under_review", "confirmed", "false_positive", "resolved"].filter((k) => e.transitions.includes(k)).map((k) => <Button key={k} v={ACT[k].v} onClick={() => setTo(k)}>{k === "under_review" && e.status !== "new" ? tx("event.qayta_tekshiruvga_ochish") : ACT[k].label}</Button>)}</div>
        </>
      ) : <p className="text-ink-2">{rich("event.masul_holatni_menejer_direktor_yoki", { 0: e.assignee ?? tx("event.belgilanmagan") })}</p>}
      {to && a && (
        <Dialog title={a.title} onClose={() => setTo(null)}>
          <Form submit={a.label} onCancel={() => setTo(null)} onSubmit={async (v) => {
            try { reload(await api.post<EventFull>(`/events/${e.id}/status`, { status: to, note: nul(v.note), confirmed_kind: nul(v.confirmed_kind), version: e.version })); }
            catch (x) { if (x instanceof ApiError && x.code === "stale") qc.invalidateQueries({ queryKey: ["event", e.id] }); throw x; }
            setTo(null); toast(tx("event.holat", { 0: EVENT_STATUS[to].text }));
          }}>
            {to === "confirmed" && <Field label={tx("event.nima_tasdiqlandi")} name="confirmed_kind">{(p) => <select {...p} required defaultValue=""><option value="" disabled>{tx("common.tanlang")}</option>{Object.entries(CONFIRMED_KIND).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</Field>}
            <Field label={to === "confirmed" || to === "false_positive" ? tx("event.xulosa") : tx("common.izoh_ixtiyoriy")} name="note" hint={a.hint}>{(p) => <textarea {...p} rows={4} maxLength={2000} required={to === "confirmed" || to === "false_positive"} />}</Field>
            {to === "confirmed" && <Notice>{tx("event.tasdiqlash_hodisa_haqida_biror_xodimning")}</Notice>}
          </Form>
        </Dialog>
      )}
    </Panel>
  );
}

export default function EventPage() {
  const { id } = useParams(), { can } = useAuth(), qc = useQueryClient();
  const q = useQuery({ queryKey: ["event", id], queryFn: () => api.get<EventFull>(`/events/${id}`), refetchInterval: 20_000 });
  const reload = (x: EventFull) => { qc.setQueryData(["event", id], x); qc.invalidateQueries({ queryKey: ["events"] }); ["dashboard", "monitoring", "reconciliation"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); };
  const m = useAct((a: { path: string; body: unknown; ok: string }) => api.post<EventFull>(`/events/${id}/${a.path}`, a.body), { done: reload });
  const { toast } = useUI();
  const act = (path: string, body: unknown, ok: string) => m.mutate({ path, body, ok }, { onSuccess: () => toast(ok) });
  return (
    <Query q={q} rows={10}>
      {(e) => (
        <>
          <PageHead back={{ to: "/hodisalar", label: tx("common.hodisalar") }} title={`№${e.number} ${e.title}`} text={<span className="flex flex-wrap items-center gap-2"><Badge of={SEVERITY} k={e.severity} />{e.is_simulated ? <Badge tone="amber">{tx("event.demo_simulyatsiya_qilingan_hodisa")}</Badge> : e.source === "demo" && <Badge tone="amber">Demo</Badge>}{e.description}</span>} />
          <Chain e={e} />
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_330px]">
            <div className="min-w-0 space-y-4">
              <div id="dalil" className="scroll-mt-20">{e.media && !e.evidence_restricted && can("evidence.view") ? <DemoEvidence key={e.id} e={e} /> : <Evidence e={e} />}</div>
              <Panel id="aniqlash" title={tx("event.nega_belgilandi")}>
                {e.zone_rule && <p className="mb-2">{tx("event.zona")} <b className="font-medium">{e.zone_rule.name}</b>{e.object_type && tx("event.obyekt", { 0: (OBJECT[e.object_type] ?? e.object_type).toLowerCase() })}</p>}
                {e.rule_hits.length === 0 ? <p className="text-ink-2">{tx("event.qoida_buzilishi_aniqlanmagan_oddiy_harakat")}</p> : <ul className="space-y-2">{e.rule_hits.map((h) => <li key={h.rule} className="flex gap-2.5"><span className={cx("mt-2 size-2 shrink-0 rounded-full", h.severity === "critical" ? "bg-orange" : h.severity === "warning" ? "bg-amber" : "bg-[#8d9ab5]")} />{h.text}</li>)}</ul>}
                <p className="mt-3 flex items-start gap-2 text-ink-2"><Eye size={17} className="mt-0.5 shrink-0" />{tx("event.bu_avtomatik_signal_u_hech")}</p>
              </Panel>
              <Documents e={e} act={act} />
              <Panel id="smena" title={tx("event.osha_paytda_smenada")} flush={e.on_duty.length > 0}>
                {e.on_duty.length === 0 ? <p className="text-ink-2">{can("attendance.view") ? tx("event.tasdiqlangan_davomatga_kora_bu_vaqtda") : tx("event.davomatni_korishga_ruxsatingiz_yoq")}</p> :
                  <Tbl><thead><tr><th>{tx("common.xodim")}</th><th>{tx("event.kirgan")}</th><th>{tx("event.chiqqan")}</th></tr></thead><tbody>{e.on_duty.map((p) => <tr key={p.employee_id}><td><Link to={`/xodimlar/${p.employee_id}`} className="link">{p.name}</Link><span className="block text-[0.875rem] text-ink-3">{p.position}</span></td><td >{time(p.check_in_at)}</td><td >{time(p.check_out_at)}</td></tr>)}</tbody></Tbl>}
              </Panel>
            </div>
            <div className="min-w-0 space-y-4 lg:sticky lg:top-20">
              <Decision e={e} reload={reload} />
              <ImpactPanel e={e} />
              <Panel title={tx("event.kamera_malumoti")}><Facts items={([
                [tx("common.kamera"), e.camera], [tx("common.ombor"), e.warehouse], [tx("common.zona"), e.zone], [tx("common.vaqti"), `${dateTime(e.occurred_at).split(",")[0]}, ${timeS(e.occurred_at)}`], [tx("event.odamlar"), e.person_count], [tx("labels.yonalish"), e.direction && DOC_TYPE[e.direction]], [tx("common.miqdor"), group(e.object_count)], [tx("documents.mahsulot_kodi"), e.product_code],
                [tx("event.obyekt_2"), e.object_type && `${OBJECT[e.object_type] ?? e.object_type}${e.track_id != null ? `, kuzatuv №${e.track_id}` : ""}`], ["Model", e.is_simulated ? tx("event.yoq_demo_simulyatsiya") : e.ai_model ?? tx("event.qurilma_yubormagan")], [tx("event.ishonch_balli"), e.ai_confidence !== null ? e.ai_confidence.toFixed(2).replace(".", ",") : null]] as [string, React.ReactNode][]).filter(([, v]) => v !== null && v !== undefined && v !== "—")} /></Panel>
              <Panel title={tx("common.tarix")}>
                {can("events.review") && <Form className="mb-4" submit={tx("event.izoh_qoshish")} onSubmit={async (v, f) => { reload(await api.post<EventFull>(`/events/${id}/notes`, v)); f.reset(); }}><Field label={tx("common.izoh")} name="note">{(p) => <textarea {...p} rows={2} required maxLength={2000} />}</Field></Form>}
                <ol className="space-y-3.5 border-l border-line pl-4">{e.history.slice().reverse().map((h) => (
                  <li key={h.id} className="relative"><span className="absolute top-2 -left-[21px] size-2 rounded-full bg-ink-3 ring-3 ring-panel" /><p className="font-medium">{h.action === "status" && h.to ? EVENT_STATUS[h.to].text : HISTORY[h.action] ?? h.action}</p>{h.note && <p className="break-words whitespace-pre-wrap">{h.note}</p>}<p className="text-[0.8125rem] text-ink-3">{h.user ?? tx("common.tizim")}{h.channel === "telegram" && tx("event.telegram_orqali")}, {when(h.at)}</p></li>))}</ol>
              </Panel>
              {e.notifications.length > 0 && <Panel title={tx("event.telegram_xabari")}><ul className="space-y-2.5">{e.notifications.map((n) => <li key={n.id} className="flex flex-wrap items-center justify-between gap-2"><span>{n.recipient}</span><Badge of={NOTIF} k={n.status} />{n.last_error && n.status !== "delivered" && <span className="w-full text-[0.8125rem] text-orange-dark">{n.last_error}</span>}</li>)}</ul></Panel>}
            </div>
          </div>
        </>
      )}
    </Query>
  );
}
