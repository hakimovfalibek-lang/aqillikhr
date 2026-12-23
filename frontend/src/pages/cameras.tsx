import { rich, tx } from "../lib/i18n";
import { Plus, VideoOff } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { API, api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { ago, when } from "../lib/format";
import { useCameras, useWarehouses } from "../lib/hooks";
import { CAMERA_STATE, ZONE_TYPE } from "../lib/labels";
import type { Camera } from "../lib/types";
import { Badge, Button, cx, Dialog, Empty, Facts, Field, Form, LinkButton, Notice, nul, PageHead, Panel, Query, useAct, useRefresh, useUI } from "../ui";
import { media, ModeTag, Overlay } from "../ui/vision";
import { ZoneEditor } from "../ui/zones";

export default function Cameras() {
  const q = useCameras(), { can } = useAuth(), me = useMe(), [edit, setEdit] = useState<Camera | "new" | null>(null), [help, setHelp] = useState<Camera | null>(null), [zone, setZone] = useState<Camera | null>(null), see = can("evidence.view");
  const manage = can("cameras.manage");
  return (
    <>
      <PageHead title={tx("common.kameralar")} text={tx("cameras.live_faqat_kameradan_hozir_kadr")}>{manage && !me.org.is_demo && <Button v="primary" onClick={() => setEdit("new")}><Plus size={18} />{tx("common.kamera_qoshish")}</Button>}</PageHead>
      <Query q={q}>
        {(cams) => cams.length === 0 ? <Panel><Empty title={tx("common.kamera_qoshilmagan")} action={manage && !me.org.is_demo && <Button v="primary" onClick={() => setEdit("new")}>{tx("common.kamera_qoshish")}</Button>}>{tx("cameras.avval_kamerani_royxatga_oling_keyin")}</Empty></Panel> : (
          <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">{cams.map((c) => (
            <article key={c.id} aria-label={c.name} className="overflow-hidden rounded-panel border border-line bg-panel">
              <div data-theme="dark" className={cx("relative grid place-items-center bg-midnight text-ink-2", c.media || c.snapshot_at ? "aspect-video" : "h-24")}>
                {c.media && see ? <><img src={media(c.media.key, c.media.duration / 3)} alt={tx("cameras.demo_kadr", { 0: c.name })} className="size-full object-cover" /><Overlay small boxes={[]} zones={c.zones.filter((z) => z.is_active)} /></> :
                 c.snapshot_at && see ? <><img src={`${API}/cameras/${c.id}/snapshot?t=${encodeURIComponent(c.snapshot_at)}`} alt={tx("cameras.oxirgi_kadr", { 0: c.name })} className={c.state === "online" ? "size-full object-cover" : "size-full object-cover opacity-45"} /><Overlay small boxes={[]} zones={c.zones.filter((z) => z.is_active)} /><span className="absolute bottom-0 left-0 bg-midnight/85 px-3 py-1 text-[0.8125rem] text-white">{rich("cameras.oxirgi_kadr_2", { 0: when(c.snapshot_at) })}</span></> :
                  <span className="px-6 text-center text-[0.875rem]"><VideoOff size={22} className="mx-auto mb-1.5" />{c.snapshot_at || c.media ? tx("cameras.kadrni_korishga_ruxsatingiz_yoq") : tx("cameras.hali_kadr_kelmagan")}</span>}
                <ModeTag mode={c.mode} className="absolute top-2 left-2" />
              </div>
              <div className="space-y-3 p-4">
                <div className="flex items-start justify-between gap-3"><div className="min-w-0"><h2 className="truncate">{c.name}</h2><p className="truncate text-[0.875rem] text-ink-3">{c.code}, {c.warehouse ?? tx("cameras.ombor_belgilanmagan")}</p></div>{!c.is_active ? <Badge>{tx("common.nofaol")}</Badge> : c.source === "demo" ? <Badge tone="amber">{tx("common.demo_video")}</Badge> : <Badge of={CAMERA_STATE} k={c.state} />}</div>
                {c.last_error && c.source === "real" && (c.state === "error" || (c.state === "online" && c.last_error_at === c.last_heartbeat_at)) && <Notice tone="orange">{c.last_error}</Notice>}
                <Facts items={[[tx("cameras.hudud"), `${c.zone ? c.zone + ", " : ""}${ZONE_TYPE[c.zone_type].toLowerCase()}`], [tx("cameras.aniqlaydi"), [c.detect_person && tx("common.odam"), c.detect_vehicle && tx("common.transport")].filter(Boolean).join(", ") || tx("cameras.hech_narsa")], [tx("cameras.zonalar"), c.zones.length ? c.zones.map((z) => z.name).join(", ") : "chizilmagan"],
                  ["Model", c.media?.model ?? c.vision.model ?? "—"], ...(c.source === "real" ? [[tx("common.manba"), c.vision.source ?? "—"], [tx("common.oxirgi_signal"), ago(c.last_heartbeat_at)], [tx("cameras.tahlil_tezligi"), c.measured_fps !== null ? tx("cameras.kadr_s_olchangan", { 0: c.measured_fps }) : "—"]] as [string, React.ReactNode][] : []),
                  [tx("common.hodisalar"), <Link className="link" to={`/hodisalar?scope=all&camera_id=${c.id}`}>{rich("common.ta", { 0: c.event_count })}{c.last_event_at && tx("cameras.oxirgisi", { 0: when(c.last_event_at) })}</Link>]]} />
                <div className="flex flex-wrap gap-2 pt-1"><LinkButton small v="primary" to={`/monitoring?kamera=${c.id}`}>{tx("common.korish")}</LinkButton>{see && <Button small onClick={() => setZone(c)}>{tx("cameras.zonalar")}</Button>}{manage && <Button small onClick={() => setEdit(c)}>{tx("common.tahrirlash")}</Button>}{manage && c.source === "real" && <Button small v="ghost" onClick={() => setHelp(c)}>{tx("cameras.qanday_ulanadi")}</Button>}</div>
              </div>
            </article>))}</div>
        )}
      </Query>
      {edit && <Edit c={edit === "new" ? null : edit} onClose={() => setEdit(null)} />}
      {help && <Connect cam={help} onClose={() => setHelp(null)} />}
      {zone && <ZoneEditor cam={zone} onClose={() => setZone(null)} />}
    </>
  );
}

function Edit({ c, onClose }: { c: Camera | null; onClose: () => void }) {
  const wh = useWarehouses(), refresh = useRefresh(), { toast, ask } = useUI();
  const del = useAct(() => api.del(`/cameras/${c!.id}`), { ok: tx("cameras.kamera_ochirildi"), keys: ["cameras", "dashboard"], done: onClose });
  return (
    <Dialog title={c ? tx("cameras.kamerani_tahrirlash") : tx("common.kamera_qoshish")} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} footer={c && c.event_count === 0 && <Button v="ghost" className="mr-auto text-orange-dark" busy={del.isPending} onClick={async () => (await ask({ title: tx("cameras.kamerani_ochirish"), text: tx("cameras.royxatdan_ochiriladi", { 0: c.name }), ok: tx("common.ochirish"), danger: true })) && del.mutate()}>{tx("common.ochirish")}</Button>}
        onSubmit={async (v) => { const b = { ...v, warehouse_id: nul(v.warehouse_id), zone: nul(v.zone), is_active: v.is_active !== "0", detect_person: !!v.detect_person, detect_vehicle: !!v.detect_vehicle }; await (c ? api.put(`/cameras/${c.id}`, b) : api.post("/cameras", b)); refresh("cameras", "dashboard", "cues", "monitoring"); toast(tx("cameras.kamera_saqlandi")); onClose(); }}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={tx("common.kod")} name="code" hint={tx("cameras.masalan_cam_01")}>{(p) => <input {...p} required maxLength={40} defaultValue={c?.code} />}</Field>
          <Field label={tx("common.nomi")} name="name" hint={tx("cameras.kamera_nomi_bilan_bir_xil")}>{(p) => <input {...p} required maxLength={50} defaultValue={c?.name} />}</Field>
          <Field label={tx("common.ombor")} name="warehouse_id" hint={tx("cameras.ish_vaqti_qoidasi_shundan_olinadi")}>{(p) => <select {...p} defaultValue={c?.warehouse_id ?? ""} key={wh.data?.length}><option value="">{tx("common.belgilanmagan")}</option>{wh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>}</Field>
          <Field label={tx("cameras.zona_turi")} name="zone_type" hint={tx("cameras.taqiqlangan_zonada_har_qanday_harakat")}>{(p) => <select {...p} defaultValue={c?.zone_type ?? "storage"}>{Object.entries(ZONE_TYPE).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</Field>
          <Field label={tx("common.zona_nomi")} name="zone">{(p) => <input {...p} maxLength={120} defaultValue={c?.zone ?? ""} placeholder={tx("cameras.yuklash_eshigi_2")} />}</Field>
          {c && <Field label={tx("common.holat")} name="is_active">{(p) => <select {...p} defaultValue={c.is_active ? "1" : "0"}><option value="1">{tx("common.faol")}</option><option value="0">{tx("common.nofaol")}</option></select>}</Field>}
        </div>
        <fieldset className="mt-5 border-t border-line pt-4"><legend className="sr-only">{tx("cameras.aniqlash_sozlamalari")}</legend><p className="mb-1 font-medium">{tx("common.aniqlash")}</p>
          <div className="flex flex-wrap gap-x-6">{([["detect_person", tx("common.odam_2"), c?.detect_person ?? true], ["detect_vehicle", tx("cameras.transport_avtomobil_yuk_mashinasi_avtobus"), c?.detect_vehicle ?? true]] as const).map(([k, t, v]) => <label key={k} className="flex min-h-10 items-center gap-2"><input type="checkbox" name={k} value="1" className="size-4 accent-blue" defaultChecked={v} />{t}</label>)}</div>
          <Field label={tx("cameras.ishonch_chegarasi")} name="min_confidence" hint={tx("cameras.pastroq_bolsa_koproq_topadi_va")}>{(p) => <input {...p} type="number" min={0.35} max={0.95} step={0.05} required defaultValue={c?.min_confidence ?? 0.7} />}</Field>
        </fieldset>
      </Form>
    </Dialog>
  );
}

/** Ulash yo'riqnomasi. RTSP manzili shu yerda, brauzerning o'zida yig'iladi va serverga yuborilmaydi. */
function Connect({ cam, onClose }: { cam: Camera; onClose: () => void }) {
  const [v, setV] = useState({ host: "192.168.1.64", port: "554", path: "/stream1", user: "", pass: "" }), e = encodeURIComponent;
  const url = `rtsp://${v.user ? `${e(v.user)}${v.pass ? `:${e(v.pass)}` : ""}@` : ""}${v.host}:${v.port}${v.path.startsWith("/") ? "" : "/"}${v.path}`;
  const inp = (k: keyof typeof v, label: string, type = "text") => <Field label={label} name={k}>{(p) => <input {...p} type={type} autoComplete="off" value={v[k]} onChange={(x) => setV({ ...v, [k]: x.target.value.trim() })} />}</Field>;
  return (
    <Dialog wide title={tx("cameras.kamerasini_ulash", { 0: cam.name })} onClose={onClose}>
      <ol className="list-decimal space-y-4 pl-5">
        <li><Link className="link" to="/integratsiyalar">{tx("common.integratsiyalar")}</Link> {tx("cameras.bolimida_kamera_turidagi_kalit_yarating")}</li>
        <li>{tx("cameras.kamera_manzilini_kiriting_rtsp_yoli")}<div className="mt-2 grid gap-3 sm:grid-cols-3">{inp("host", tx("cameras.ip_manzil"))}{inp("port", "Port")}{inp("path", tx("cameras.yol"))}{inp("user", "Login")}{inp("pass", tx("common.parol"), "password")}</div></li>
        <li>{rich("cameras.kamera_turgan_kompyuterda_bot_papkasidagi", { 0: <code>.env</code> })}<pre data-theme="dark" className="mt-2 overflow-x-auto rounded-ctl bg-midnight p-3 text-[0.8125rem] text-white select-all">{`KAMERA_URL=${url}\nKAMERA_NOMI=${cam.code}\nAQILLIK_API_URL=${location.origin}\nAQILLIK_INGEST_KEY=yaratilgan_kalit`}</pre></li>
        <li><code>python kamera.py</code> {tx("cameras.ni_ishga_tushiring_tasvir_kelishi")}</li>
      </ol>
      <div className="mt-4"><Notice tone="green">{tx("cameras.login_va_parol_serverga_yuborilmaydi")}</Notice></div>
    </Dialog>
  );
}
