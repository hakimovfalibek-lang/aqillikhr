import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, hours, som, time, todayISO } from "../lib/format";
import { EMP_STATUS, VERIFY } from "../lib/labels";
import type { Attendance, EmployeeFull, FaceStatus, Page } from "../lib/types";
import { Badge, Button, Dialog, Empty, Facts, Field, Form, LinkButton, Notice, PageHead, Panel, Query, useAct, useRefresh, useUI, Tbl } from "../ui";
import { Converted, MonthPanel, PayFields } from "../ui/pay";
import { useWebcam, WebcamView } from "../ui/webcam";
import { EmployeeForm } from "./employees";

export default function EmployeePage() {
  const { id } = useParams(), { can } = useAuth(), [edit, setEdit] = useState(false), [rate, setRate] = useState(false), refresh = useRefresh(), { toast } = useUI();
  const q = useQuery({ queryKey: ["employee", id], queryFn: () => api.get<EmployeeFull>(`/employees/${id}`) });
  const url = "/attendance" + qs({ employee_id: id, date_from: todayISO(-30), date_to: todayISO() });
  const att = useQuery({ queryKey: ["attendance", url], queryFn: () => api.get<Page<Attendance>>(url), enabled: can("attendance.view") });
  return (
    <Query q={q}>{(e) => (
      <>
        <PageHead back={{ to: "/xodimlar", label: tx("common.xodimlar") }} title={e.full_name} text={[e.code, e.position, e.department].filter(Boolean).join(", ")}><Badge of={EMP_STATUS} k={e.status} />{can("employees.manage") && <Button onClick={() => setEdit(true)}>{tx("common.tahrirlash")}</Button>}</PageHead>
        <div className="grid items-start gap-4 lg:grid-cols-[1fr_1.5fr]">
          <div className="min-w-0 space-y-4">
            <Panel title={tx("common.malumot")}><Facts items={[[tx("common.ombor"), e.warehouse], [tx("common.smena"), e.shift], [tx("common.telefon"), e.phone], [tx("employee.ishga_kirgan"), date(e.hired_on)]]} /></Panel>
            {e.rates && <Panel title={tx("pay.title")} action={can("employees.manage") && <Button small onClick={() => setRate(true)}>{tx("employee.yangi_stavka")}</Button>}>{e.rates.length === 0 ? <Notice tone="amber">{tx("employee.stavka_kiritilmagan_bu_xodim_uchun")}</Notice> : <ul className="space-y-2.5">{e.rates.map((r, i) => <li key={r.effective_from} className="flex justify-between gap-3"><span className={i ? "text-ink-3" : "font-medium"}>{som(r.pay_mode === "daily" ? r.daily_rate : r.monthly_salary!)}<span className="block text-[0.8125rem] font-normal text-ink-3">{r.pay_mode === "daily" ? tx("pay.daily") : tx("pay.monthly")}</span></span><span className="text-right text-ink-3">{tx("common.dan", { 0: date(r.effective_from) })}{r.converted && <span className="mt-1 block"><Converted /></span>}</span></li>)}</ul>}{e.rates[0]?.converted && <p className="mt-3 text-[0.8125rem] text-ink-2">{tx("pay.converted_hint", { 0: som(e.rates[0].hourly_rate!) })}</p>}</Panel>}
            {e.biometrics && <Biometrics e={e} />}
          </div>
          <div className="min-w-0 space-y-4">
            {can("attendance.view") && <MonthPanel id={e.id} />}
            {can("attendance.view") && <Panel title={tx("employee.songgi_30_kun_davomati")} flush action={<LinkButton small v="ghost" to={`/davomat?tab=tarix&employee_id=${e.id}`}>{tx("common.batafsil")}</LinkButton>}><Query q={att}>{(d) => d.items.length === 0 ? <Empty title={tx("employee.30_kun_ichida_yozuv_yoq")} /> : <Tbl><thead><tr><th>{tx("common.sana")}</th><th>{tx("common.kirish")}</th><th>{tx("common.chiqish")}</th><th className="r">{tx("common.soat")}</th><th>{tx("common.holat")}</th></tr></thead><tbody>{d.items.map((r) => <tr key={r.id}><td >{date(r.work_date)}</td><td >{time(r.check_in_at)}{r.late_minutes > 0 && <span className="text-amber-dark"> {rich("employee.daq", { 0: r.late_minutes })}</span>}</td><td >{time(r.check_out_at)}</td><td className="r">{r.check_out_at ? hours(r.regular_minutes + r.overtime_minutes) : "—"}</td><td><Badge of={VERIFY} k={r.verification} /></td></tr>)}</tbody></Tbl>}</Query></Panel>}
          </div>
        </div>
        {edit && <EmployeeForm e={e} onClose={() => setEdit(false)} />}
        {rate && <Dialog title={tx("employee.yangi_stavka")} onClose={() => setRate(false)}><Form submit={tx("employee.stavkani_saqlash")} onCancel={() => setRate(false)} onSubmit={async (v) => { await api.post(`/employees/${e.id}/rates`, v); refresh("employee", "employees"); toast(tx("employee.stavka_saqlandi")); setRate(false); }}><div className="grid gap-4 sm:grid-cols-2"><PayFields mode={e.pay_mode} daily={e.pay_mode === "daily" ? e.daily_rate : null} monthly={e.monthly_salary} required /><Field label={tx("employee.qaysi_kundan")} name="effective_from">{(p) => <input {...p} type="date" required defaultValue={todayISO()} />}</Field></div><p className="text-ink-2">{tx("employee.oldingi_kunlar_eski_stavka_bilan")}</p></Form></Dialog>}
      </>)}
    </Query>
  );
}

function Biometrics({ e }: { e: EmployeeFull }) {
  const b = e.biometrics!, refresh = useRefresh(), { ask, toast } = useUI(), [dlg, setDlg] = useState<"consent" | "enroll" | null>(null);
  const st = useQuery({ queryKey: ["face-status"], queryFn: () => api.get<FaceStatus>("/face/status"), staleTime: 60_000 });
  const revoke = useAct(() => api.del(`/face/consent/${e.id}`), { ok: tx("employee.rozilik_bekor_qilindi_shablon_ochirildi"), keys: ["employee"] });
  return (
    <Panel title={tx("common.face_id")}>
      <Facts items={[[tx("employee.yozma_rozilik"), b.consent ? `${b.consent.document_ref}, ${date(b.consent.granted_at)}` : tx("common.yoq")], [tx("employee.yuz_shabloni"), b.template ? tx("employee.da_yaratilgan_gacha", { 0: date(b.template.created_at), 1: date(b.template.expires_at) }) : tx("common.yoq")]]} />
      <div className="mt-4 flex flex-wrap gap-2">
        {!b.consent && e.status === "active" && <Button small onClick={() => setDlg("consent")}>{tx("employee.rozilikni_qayd_etish")}</Button>}
        {b.consent && e.status === "active" && <Button small disabled={!st.data?.ready} onClick={() => setDlg("enroll")}>{b.template ? tx("employee.yuzni_yangilash") : tx("employee.yuzni_royxatga_olish")}</Button>}
        {b.consent && <Button small v="ghost" busy={revoke.isPending} onClick={async () => (await ask({ title: tx("employee.rozilikni_bekor_qilish"), text: tx("employee.yuz_shabloni_butunlay_ochiriladi_davomat", { 0: e.full_name }), ok: tx("employee.bekor_qilish_va_ochirish"), danger: true })) && revoke.mutate()}>{tx("employee.rozilikni_bekor_qilish")}</Button>}
      </div>
      {b.consent && st.data && !st.data.ready && <p className="mt-3 text-[0.875rem] text-ink-3">{st.data.message}</p>}
      <p className="mt-3 text-[0.875rem] text-ink-3">{tx("employee.rasm_saqlanmaydi_yuz_belgilari_shifrlangan")}</p>
      {dlg === "consent" && <Dialog title={tx("employee.biometrik_rozilik")} onClose={() => setDlg(null)}><Form submit={tx("employee.rozilikni_qayd_etish")} onCancel={() => setDlg(null)} onSubmit={async (v) => { await api.post(`/face/consent/${e.id}`, v); refresh("employee"); toast(tx("employee.rozilik_qayd_etildi")); setDlg(null); }}><p className="text-ink-2">{tx("employee.avval_xodim_biometrik_malumotini_ishlatishga")}</p><Field label={tx("employee.hujjat_raqami_va_sanasi")} name="document_ref">{(p) => <input {...p} required minLength={3} placeholder={tx("employee.rozilik_12_15_01_2027")} />}</Field></Form></Dialog>}
      {dlg === "enroll" && <Enroll e={e} onClose={() => setDlg(null)} />}
    </Panel>
  );
}
function Enroll({ e, onClose }: { e: EmployeeFull; onClose: () => void }) {
  const cam = useWebcam(), [err, setErr] = useState(""), [busy, setBusy] = useState(false), refresh = useRefresh(), { toast } = useUI();
  return (
    <Dialog title={tx("employee.yuzni_royxatga_olish_2", { 0: e.full_name })} onClose={onClose}>
      <WebcamView cam={cam} />
      <p className="my-3 text-ink-2">{tx("employee.xodim_yorug_joyda_kameraga_togri")}</p>
      {err && <Notice tone="orange">{err}</Notice>}
      <Button v="primary" className="mt-3 w-full" disabled={cam.state !== "on"} busy={busy} onClick={async () => { setBusy(true); setErr(""); try { await api.post(`/face/enroll/${e.id}`, await cam.capture()); refresh("employee"); toast(tx("employee.yuz_royxatga_olindi")); onClose(); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); } }}>{tx("employee.royxatga_olish")}</Button>
    </Dialog>
  );
}
