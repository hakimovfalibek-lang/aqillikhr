import { tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Copy, KeyRound } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { ago, dateTime, when } from "../lib/format";
import { useCameras } from "../lib/hooks";
import type { Tone } from "../lib/labels";
import type { Integrations } from "../lib/types";
import { Badge, Button, Dialog, Empty, Facts, Field, Form, LinkButton, Notice, PageHead, Panel, Query, useAct, useRefresh, useUI, Tbl } from "../ui";

export const TG: Record<string, { text: string; tone: Tone }> = { connected: { text: tx("common.ulangan"), tone: "green" }, telegram_error: { text: tx("integrations.telegram_xatosi"), tone: "orange" }, disconnected: { text: tx("integrations.aloqa_uzilgan"), tone: "orange" }, never: { text: tx("common.ulanmagan"), tone: "gray" }, demo: { text: tx("integrations.demo_ulanmaydi"), tone: "amber" } };
export const KEYS = ["integrations", "notifications"];
const SCOPE: Record<string, string> = { ingest: tx("common.kamera"), bot: tx("common.telegram_bot") };

export function CopyBox({ text }: { text: string }) {
  const [st, setSt] = useState("");  // toast ochiq dialog ostida qolib ketadi, natija shu yerda ko'rsatiladi
  return <div><div className="flex items-center gap-2 rounded-ctl border border-line bg-surface p-2 pl-3"><code className="min-w-0 flex-1 break-all select-all">{text}</code><Button small onClick={() => navigator.clipboard.writeText(text).then(() => setSt(tx("integrations.nusxa_olindi")), () => setSt(tx("integrations.nusxa_olib_bolmadi_matnni_qolda")))}><Copy size={15} />{tx("integrations.nusxa")}</Button></div><p aria-live="polite" className="mt-1 min-h-5 text-[0.8125rem] text-ink-2">{st}</p></div>;
}

export default function IntegrationsPage() {
  const { can } = useAuth(), me = useMe(), { ask } = useUI(), manage = can("integrations.manage"), demo = me.org.is_demo, [dlg, setDlg] = useState<"key" | null>(null), cams = useCameras();
  const q = useQuery({ queryKey: ["integrations"], queryFn: () => api.get<Integrations>("/integrations"), refetchInterval: 15_000 });
  const revoke = useAct((id: string) => api.del(`/integrations/keys/${id}`), { ok: tx("integrations.kalit_bekor_qilindi"), keys: KEYS });
  const oc = useAct((a: "check" | "sync") => api.post<{ created?: number; updated?: number; documents?: string[] }>(`/integrations/onec/${a}`), { ok: (r) => (r.created !== undefined ? tx("integrations.1c_yangi_yangilandi", { 0: r.created, 1: r.updated }) : tx("integrations.1c_javob_berdi_sozlangan_hujjatlar")), keys: [...KEYS, "documents"] });
  const real = cams.data?.filter((c) => c.source === "real") ?? [], live = real.filter((c) => c.state === "online").length;
  return (
    <>
      <PageHead title={tx("common.integratsiyalar")} text={tx("integrations.holat_faqat_haqiqiy_aloqa_boyicha")} />
      <Query q={q} rows={8}>{(d) => { const t = d.telegram; return (
        <div className="space-y-4">
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <Panel title={tx("common.kameralar")} action={demo ? <Badge tone="amber">{tx("common.demo_video")}</Badge> : <Badge tone={live ? "green" : "gray"}>{live ? tx("integrations.onlayn", { 0: live, 1: real.length }) : tx("common.ulanmagan")}</Badge>}><p>{demo ? tx("integrations.tortta_kamera_ochiq_litsenziyali_videodan") : tx("integrations.kamera_py_dasturi_kamera_turgan")}</p><LinkButton small className="mt-3" to="/kameralar">{tx("common.kameralar")}</LinkButton></Panel>
            <Panel title={tx("common.telegram_bot")} action={<Badge of={TG} k={t.state} />}><Facts items={[["Bot", t.username ? `@${t.username}` : "—"], [tx("common.oxirgi_signal"), ago(t.last_seen_at)], [tx("common.xabar_oluvchilar"), tx("common.ta", { 0: t.recipients.filter((r) => r.allowed).length })]]} />{t.last_error && t.state !== "connected" && <div className="mt-3"><Notice tone="orange">{t.last_error}</Notice></div>}<LinkButton small className="mt-3" to="/telegram">{demo ? tx("common.batafsil") : tx("integrations.ulash_va_xabarlar_jurnali")}</LinkButton></Panel>
            <Panel title="1C" action={<Badge tone={d.onec.ok ? "green" : d.onec.last_error ? "orange" : "gray"}>{d.onec.ok ? tx("common.ulangan") : d.onec.configured ? (d.onec.last_error ? tx("integrations.ulanib_bolmadi") : tx("integrations.tekshirilmagan")) : tx("common.ulanmagan")}</Badge>}>
              {!d.onec.configured ? <><p>{tx("integrations.togridan_togri_ulanish_serverda_sozlanmagan")}</p><p className="mt-2 text-ink-2">{tx("integrations.odata_ulanishi_uchun_server_administratori")}</p><Link className="link mt-3 inline-block" to="/hujjatlar?import=1">{tx("integrations.fayl_yuklash")}</Link></> : <>
                <Facts items={[[tx("integrations.oxirgi_muvaffaqiyat"), dateTime(d.onec.last_success_at)], [tx("integrations.hujjat_turlari"), d.onec.details.documents?.join(", ")]]} />{d.onec.last_error && <div className="mt-3"><Notice tone="orange">{when(d.onec.last_error_at)}: {d.onec.last_error}</Notice></div>}
                {manage && <div className="mt-4 flex gap-2"><Button busy={oc.isPending && oc.variables === "check"} onClick={() => oc.mutate("check")}>{tx("integrations.ulanishni_tekshirish")}</Button><Button busy={oc.isPending && oc.variables === "sync"} onClick={() => oc.mutate("sync")}>{tx("integrations.7_kunlik_hujjatlarni_olish")}</Button></div>}</>}
            </Panel>
            <Panel title={tx("integrations.face_id_moduli")} action={<Badge tone={d.faceid.ready ? "green" : d.faceid.demo ? "amber" : "gray"}>{d.faceid.ready ? tx("common.tayyor") : d.faceid.demo ? "Demo" : tx("integrations.ornatilmagan")}</Badge>}><p>{d.faceid.ready ? tx("integrations.tanish_bor_tiriklik_tekshiruvi_hisoblash", { 0: d.faceid.liveness ? tx("common.available") : tx("integrations.yoq_davomat_menejer_tasdigini_kutadi") }) : d.faceid.message}</p></Panel>
          </div>
          <Panel title={tx("integrations.qurilma_kalitlari")} flush action={manage && !demo && <Button small onClick={() => setDlg("key")}><KeyRound size={16} />{tx("integrations.kalit_yaratish")}</Button>}>{d.keys.length === 0 ? <Empty title={tx("integrations.kalit_yoq")}>{demo ? tx("integrations.demo_tashkilotga_haqiqiy_qurilma_ulanmaydi") : tx("integrations.kamera_kompyuteri_va_bot_shu")}</Empty> : (
            <Tbl><thead><tr><th>{tx("common.nomi")}</th><th>{tx("common.turi")}</th><th>{tx("common.boshlanishi")}</th><th>{tx("integrations.oxirgi_ishlatilgan")}</th>{manage && <th />}</tr></thead><tbody>{d.keys.map((k) => <tr key={k.id}><td>{k.name}</td><td>{SCOPE[k.scope]}</td><td><code>{k.prefix}…</code></td><td>{ago(k.last_used_at)}</td>{manage && <td className="text-right"><Button small v="ghost" onClick={async () => (await ask({ title: tx("integrations.kalitni_bekor_qilish"), text: tx("integrations.bilan_ulangan_qurilma_darhol_uziladi", { 0: k.name }), ok: tx("common.bekor_qilish"), danger: true })) && revoke.mutate(k.id)}>{tx("common.bekor_qilish")}</Button></td>}</tr>)}</tbody></Tbl>)}</Panel>
        </div>); }}</Query>
      {dlg === "key" && <NewKey onClose={() => setDlg(null)} />}
    </>
  );
}

function NewKey({ onClose }: { onClose: () => void }) {
  const [key, setKey] = useState(""), [scope, setScope] = useState("ingest"), refresh = useRefresh();
  return (
    <Dialog title={key ? tx("integrations.kalit_tayyor") : tx("integrations.kalit_yaratish")} onClose={onClose}>
      {key ? <><CopyBox text={`${scope === "bot" ? "AQILLIK_BOT_KEY" : "AQILLIK_INGEST_KEY"}=${key}`} /><div className="mt-3"><Notice tone="amber">{tx("integrations.kalit_faqat_hozir_korsatiladi_uni")}</Notice></div><div className="mt-5 flex justify-end"><Button v="primary" onClick={onClose}>{tx("integrations.yozib_oldim")}</Button></div></> :
        <Form submit={tx("integrations.kalit_yaratish")} onCancel={onClose} onSubmit={async (v) => { setKey((await api.post<{ key: string }>("/integrations/keys", v)).key); refresh("integrations"); }}>
          <Field label={tx("integrations.nima_uchun")} name="scope" hint={scope === "ingest" ? tx("integrations.hodisa_va_kamera_holatini_yuborish") : tx("integrations.xabarlarni_olish_va_telegram_tugmalarini")}>{(p) => <select {...p} value={scope} onChange={(e) => setScope(e.target.value)}><option value="ingest">{tx("common.kamera")}</option><option value="bot">{tx("common.telegram_bot")}</option></select>}</Field>
          <Field label={tx("common.nomi")} name="name">{(p) => <input {...p} required minLength={2} maxLength={100} placeholder={tx("integrations.ombor_a_kompyuteri")} />}</Field>
        </Form>}
    </Dialog>
  );
}
