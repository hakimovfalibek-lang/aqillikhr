import { rich, tx } from "../lib/i18n";
import { Navigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { dateTime } from "../lib/format";
import { useFilters, useShifts, useWarehouses } from "../lib/hooks";
import { DAYS, ROLES } from "../lib/labels";
import type { Org, OrgUser, Shift, Warehouse } from "../lib/types";
import { Badge, Button, Dialog, Empty, Facts, Field, Form, Notice, nul, PageHead, Panel, Query, Tabs, useAct, useRefresh, useUI, Tbl } from "../ui";
import { LangSwitch, ThemePicker } from "../ui/look";
import { PasswordForm } from "./login";

type T = "hisob" | "tashkilot" | "omborlar";

const MOVED: Record<string, string> = { smenalar: "/smenalar", foydalanuvchilar: "/foydalanuvchilar" };   // eski havolalar ishlayversin

export default function Settings() {
  const { can } = useAuth(), me = useMe(), f = useFilters(), { toast } = useUI();
  const items = ([["hisob", tx("settings.mening_hisobim"), true], ["tashkilot", tx("settings.tashkilot_va_qoidalar"), can("org.manage")], ["omborlar", tx("common.omborlar"), can("org.manage")]] as const).filter((x) => x[2]).map((x) => [x[0], x[1]] as [T, string]);
  if (MOVED[f.get("tab")]) return <Navigate to={MOVED[f.get("tab")]} replace />;
  const tab = items.find(([k]) => k === f.get("tab"))?.[0] ?? "hisob";
  return (
    <>
      <PageHead title={tx("common.sozlamalar")} />
      {items.length > 1 && <Tabs label={tx("common.sozlamalar")} value={tab} items={items} onChange={(t) => f.set({ tab: t })} />}
      {tab === "hisob" && <div className="grid items-start gap-4 lg:grid-cols-2"><Panel title={tx("look.section")} className="lg:col-span-2"><div className="grid gap-x-8 gap-y-5 sm:grid-cols-2"><div><p className="mb-1.5 text-[0.875rem] font-medium">{tx("look.language")}</p><LangSwitch full /><p className="mt-1.5 text-[0.8125rem] text-ink-3">{tx("look.lang_hint")}</p></div><div><p className="mb-1.5 text-[0.875rem] font-medium">{tx("look.theme")}</p><ThemePicker /></div></div></Panel><Panel title={tx("common.hisob")}><Facts items={[[tx("settings.ism"), me.user.full_name], ["Email", me.user.email], [tx("common.rol"), me.role_label], [tx("common.tashkilot"), me.org.name]]} /></Panel><Panel title={tx("settings.parolni_almashtirish")}><PasswordForm done={() => toast(tx("settings.parol_almashtirildi"))} /></Panel></div>}
      {tab === "tashkilot" && <OrgForm />}{tab === "omborlar" && <Warehouses />}
    </>
  );
}

function OrgForm() {
  const q = useQuery({ queryKey: ["organization"], queryFn: () => api.get<Org>("/organization") }), refresh = useRefresh(), { toast } = useUI();
  const n = (name: string, label: string, hint: string, min: number, max: number, v: string | number | boolean, step = "1") => <Field label={label} name={name} hint={hint}>{(p) => <input {...p} type="number" min={min} max={max} step={step} required defaultValue={String(v)} />}</Field>;
  return <Query q={q}>{(o) => (
    <Form submit={tx("common.saqlash")} onSubmit={async (v) => { const { name, tax_id, address, phone, ...s } = v; await api.put("/organization", { name, tax_id: nul(tax_id), address: nul(address), phone: nul(phone), settings: s }); refresh("organization", "me", "dashboard"); toast(tx("settings.sozlamalar_saqlandi")); }}>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title={tx("common.tashkilot")}><div className="space-y-4"><Field label={tx("common.nomi")} name="name">{(p) => <input {...p} required minLength={2} defaultValue={o.name} />}</Field><Field label={tx("settings.stir")} name="tax_id">{(p) => <input {...p} maxLength={20} defaultValue={o.tax_id ?? ""} />}</Field><Field label={tx("settings.manzil")} name="address">{(p) => <input {...p} defaultValue={o.address ?? ""} />}</Field><Field label={tx("common.telefon")} name="phone">{(p) => <input {...p} type="tel" defaultValue={o.phone ?? ""} />}</Field></div></Panel>
        <Panel title={tx("settings.qoidalar")}><div className="grid gap-4 sm:grid-cols-2">
          {n("full_day_minutes", tx("settings.full_day"), tx("settings.full_day_hint"), 60, 720, o.settings.full_day_minutes)}
          {n("half_day_minutes", tx("settings.half_day"), tx("settings.half_day_hint"), 30, 660, o.settings.half_day_minutes)}
          {n("overtime_min_minutes", tx("settings.qoshimcha_ish_chegarasi_daq"), tx("settings.bundan_kam_qolish_hisobga_olinmaydi"), 0, 240, o.settings.overtime_min_minutes)}
          {n("break_threshold_minutes", tx("settings.tanaffus_chegiriladigan_vaqt_daq"), tx("settings.smena_shundan_uzoq_bolsa_tanaffus"), 0, 720, o.settings.break_threshold_minutes)}
          {n("recon_window_minutes", tx("settings.hujjat_bilan_farq_daq"), tx("settings.harakat_va_hujjat_vaqti_orasidagi"), 5, 720, o.settings.recon_window_minutes)}
          {n("alert_pause_seconds", tx("settings.pause"), tx("settings.pause_hint"), 0, 3600, o.settings.alert_pause_seconds)}
          <Field label={tx("settings.org_lang")} name="language" hint={tx("settings.org_lang_hint")}>{(p) => <select {...p} defaultValue={String(o.settings.language)}><option value="uz">O‘zbekcha</option><option value="ru">Русский</option><option value="en">English</option></select>}</Field>
          {n("evidence_retention_days", tx("settings.rasm_va_kliplar_saqlanishi_kun"), tx("settings.muddat_tugagach_fayl_ochadi_yozuv"), 7, 1825, o.settings.evidence_retention_days)}
          {n("biometric_retention_days", tx("settings.yuz_shabloni_saqlanishi_kun"), tx("settings.keyin_xodim_qayta_royxatdan_otadi"), 30, 1825, o.settings.biometric_retention_days)}
          {([["notify_vehicle", tx("settings.transport_bildirishnomasi")], ["notify_person", tx("settings.odam_bildirishnomasi")]] as const).map(([k, t]) => <Field key={k} label={t} name={k} hint={tx("settings.saytdagi_bildirishnomalarga_jurnalga_har_doim")}>{(p) => <select {...p} defaultValue={String(o.settings[k])}><option value="true">{tx("settings.ha_xabar_berilsin")}</option><option value="false">{tx("settings.faqat_jurnalga")}</option></select>}</Field>)}
          <Field label={tx("settings.telegram_xabari_darajasi")} name="default_min_severity" hint={tx("settings.yangi_ulangan_qabul_qiluvchilar_uchun")}>{(p) => <select {...p} defaultValue={String(o.settings.default_min_severity)}><option value="warning">{tx("common.diqqat_va_kritik")}</option><option value="critical">{tx("common.faqat_kritik")}</option><option value="info">{tx("common.barcha_harakatlar")}</option></select>}</Field>
        </div></Panel>
      </div>
    </Form>)}</Query>;
}

const Days = ({ v }: { v: number[] }) => <fieldset><legend className="mb-1 text-[0.875rem] font-medium">{tx("settings.ish_kunlari")}</legend><div className="flex flex-wrap gap-1.5">{DAYS.map((d, i) => <label key={d} className="relative grid min-h-10 min-w-11 cursor-pointer place-items-center rounded-ctl border border-line-2 px-2 has-checked:border-blue has-checked:bg-blue has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-blue"><input type="checkbox" name={`day${i + 1}`} defaultChecked={v.includes(i + 1)} className="absolute inset-0 cursor-pointer opacity-0" />{d}</label>)}</div></fieldset>;
const days = (v: Record<string, string>) => [1, 2, 3, 4, 5, 6, 7].filter((i) => v[`day${i}`]);
const dayText = (v: number[]) => (v.length === 7 ? tx("common.har_kuni") : v.map((i) => DAYS[i - 1]).join(", "));
const hm = (t: string) => t.slice(0, 5);
const Active = ({ v }: { v: boolean }) => <Field label={tx("common.holat")} name="is_active">{(p) => <select {...p} defaultValue={v ? "1" : "0"}><option value="1">{tx("common.faol")}</option><option value="0">{tx("common.nofaol")}</option></select>}</Field>;

function Warehouses() {
  const q = useWarehouses(), [e, setE] = useState<Warehouse | "new" | null>(null), refresh = useRefresh(), { toast } = useUI(), w = e === "new" ? null : e;
  return (
    <Panel title={tx("common.omborlar")} flush action={<Button small onClick={() => setE("new")}><Plus size={16} />{tx("common.ombor_qoshish")}</Button>}>
      <Query q={q}>{(xs) => xs.length === 0 ? <Empty title={tx("common.ombor_qoshilmagan")}>{tx("settings.ish_vaqtidan_tashqari_harakat_ombor")}</Empty> : <Tbl><thead><tr><th>{tx("common.ombor")}</th><th>{tx("settings.ish_vaqti")}</th><th>{tx("settings.kunlar")}</th><th>{tx("common.holat")}</th><th /></tr></thead><tbody>{xs.map((x) => <tr key={x.id}><td>{x.name}<span className="block text-[0.875rem] text-ink-3">{x.code}{x.address && `, ${x.address}`}</span></td><td >{hm(x.work_start)} – {hm(x.work_end)}</td><td>{dayText(x.work_days)}</td><td><Badge tone={x.is_active ? "green" : "gray"}>{x.is_active ? tx("common.faol") : tx("common.nofaol")}</Badge></td><td className="text-right"><Button small v="ghost" onClick={() => setE(x)}>{tx("common.tahrirlash")}</Button></td></tr>)}</tbody></Tbl>}</Query>
      {e && <Dialog title={w ? tx("settings.omborni_tahrirlash") : tx("common.ombor_qoshish")} onClose={() => setE(null)}><Form submit={tx("common.saqlash")} onCancel={() => setE(null)} onSubmit={async (v) => { const b = { code: v.code, name: v.name, address: nul(v.address), work_start: v.work_start, work_end: v.work_end, work_days: days(v), is_active: v.is_active !== "0" }; await (w ? api.put(`/warehouses/${w.id}`, b) : api.post("/warehouses", b)); refresh("warehouses", "dashboard"); toast(tx("settings.ombor_saqlandi")); setE(null); }}>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.kod")} name="code">{(p) => <input {...p} required maxLength={40} defaultValue={w?.code} />}</Field><Field label={tx("common.nomi")} name="name" hint={tx("settings.1c_faylidagi_nom_bilan_bir")}>{(p) => <input {...p} required defaultValue={w?.name} />}</Field><Field label={tx("settings.ish_boshlanishi")} name="work_start">{(p) => <input {...p} type="time" required defaultValue={hm(w?.work_start ?? "08:00")} />}</Field><Field label={tx("settings.ish_tugashi")} name="work_end" hint={tx("settings.tungi_ombor_uchun_boshlanishidan_kichik")}>{(p) => <input {...p} type="time" required defaultValue={hm(w?.work_end ?? "18:00")} />}</Field><Field label={tx("settings.manzil")} name="address" className={w ? "" : "sm:col-span-2"}>{(p) => <input {...p} defaultValue={w?.address ?? ""} />}</Field>{w && <Active v={w.is_active} />}</div>
        <Days v={w?.work_days ?? [1, 2, 3, 4, 5, 6]} />
      </Form></Dialog>}
    </Panel>
  );
}

export function Shifts() {
  const q = useShifts(), [e, setE] = useState<Shift | "new" | null>(null), refresh = useRefresh(), { toast } = useUI(), s = e === "new" ? null : e;
  return (
    <Panel title={tx("settings.smena_jadvallari")} flush action={<Button small onClick={() => setE("new")}><Plus size={16} />{tx("settings.smena_qoshish")}</Button>}>
      <Query q={q}>{(xs) => xs.length === 0 ? <Empty title={tx("settings.smena_qoshilmagan")}>{tx("settings.kechikish_va_qoshimcha_ish_smena")}</Empty> : <Tbl><thead><tr><th>{tx("common.smena")}</th><th>{tx("common.vaqti")}</th><th>{tx("settings.kunlar")}</th><th className="r">{tx("settings.tanaffus")}</th><th className="r">{tx("settings.kechikishga_yol")}</th><th /></tr></thead><tbody>{xs.map((x) => <tr key={x.id}><td>{x.name}{!x.is_active && <span className="text-ink-3"> {tx("settings.nofaol")}</span>}</td><td >{hm(x.start_time)} – {hm(x.end_time)}</td><td>{dayText(x.work_days)}</td><td className="r">{rich("settings.daq", { 0: x.break_minutes })}</td><td className="r">{rich("settings.daq", { 0: x.grace_minutes })}</td><td className="text-right"><Button small v="ghost" onClick={() => setE(x)}>{tx("common.tahrirlash")}</Button></td></tr>)}</tbody></Tbl>}</Query>
      {e && <Dialog title={s ? tx("settings.smenani_tahrirlash") : tx("settings.smena_qoshish")} onClose={() => setE(null)}><Form submit={tx("common.saqlash")} onCancel={() => setE(null)} onSubmit={async (v) => { const b = { name: v.name, start_time: v.start_time, end_time: v.end_time, break_minutes: v.break_minutes, grace_minutes: v.grace_minutes, work_days: days(v), is_active: v.is_active !== "0" }; await (s ? api.put(`/shifts/${s.id}`, b) : api.post("/shifts", b)); refresh("shifts", "employees"); toast(tx("settings.smena_saqlandi")); setE(null); }}>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.nomi")} name="name" className={s ? "" : "sm:col-span-2"}>{(p) => <input {...p} required maxLength={80} defaultValue={s?.name} placeholder={tx("settings.kunduzgi")} />}</Field>{s && <Active v={s.is_active} />}<Field label={tx("common.boshlanishi")} name="start_time">{(p) => <input {...p} type="time" required defaultValue={hm(s?.start_time ?? "08:00")} />}</Field><Field label={tx("common.tugashi")} name="end_time">{(p) => <input {...p} type="time" required defaultValue={hm(s?.end_time ?? "17:00")} />}</Field><Field label={tx("settings.tanaffus_daq")} name="break_minutes">{(p) => <input {...p} type="number" min={0} max={480} required defaultValue={s?.break_minutes ?? 60} />}</Field><Field label={tx("settings.kechikishga_yol_daq")} name="grace_minutes">{(p) => <input {...p} type="number" min={0} max={120} required defaultValue={s?.grace_minutes ?? 5} />}</Field></div>
        <Days v={s?.work_days ?? [1, 2, 3, 4, 5, 6]} />{s && <Notice>{tx("settings.ozgarish_yangi_yozuvlarga_tasir_qiladi")}</Notice>}
      </Form></Dialog>}
    </Panel>
  );
}

export function Users() {
  const me = useMe(), q = useQuery({ queryKey: ["users"], queryFn: () => api.get<OrgUser[]>("/users") }), refresh = useRefresh(), { ask } = useUI(), [add, setAdd] = useState(false), [temp, setTemp] = useState<{ who: string; p: string } | null>(null);
  const patch = useAct((a: { id: string; body: unknown }) => api.patch(`/users/${a.id}`, a.body), { ok: tx("settings.saqlandi_foydalanuvchi_qayta_kirishi_kerak"), keys: ["users"] });
  const reset = useAct((u: OrgUser) => api.post<{ temporary_password: string }>(`/users/${u.id}/reset-password`), { keys: ["users"], done: (r, u) => setTemp({ who: u.full_name, p: r.temporary_password }) });
  const roles = ROLES.filter(([k]) => me.role === "owner" || (k !== "owner" && k !== "director"));
  return (
    <Panel title={tx("common.foydalanuvchilar")} flush action={<Button small onClick={() => setAdd(true)}><Plus size={16} />{tx("settings.foydalanuvchi_qoshish")}</Button>}>
      <Query q={q}>{(xs) => <Tbl><thead><tr><th>{tx("settings.foydalanuvchi")}</th><th>{tx("common.rol")}</th><th>{tx("settings.oxirgi_kirish")}</th><th>{tx("common.holat")}</th><th /></tr></thead><tbody>{xs.map((u) => { const lock = u.id === me.user.id || !roles.some(([k]) => k === u.role); return (
        <tr key={u.id}><td>{u.full_name}{u.id === me.user.id && tx("common.siz")}<span className="block text-[0.875rem] text-ink-3">{u.email}</span></td><td>{lock ? u.role_label : <select className="ctl max-w-44" aria-label={tx("settings.roli", { 0: u.full_name })} value={u.role} onChange={async (e) => { const r = e.target.value; if (await ask({ title: tx("settings.rolni_ozgartirish"), text: tx("settings.uning_ochiq_sessiyalari_yopiladi", { 0: u.full_name, 1: ROLES.find(([k]) => k === r)![1] }), ok: tx("common.ozgartirish") })) patch.mutate({ id: u.id, body: { role: r } }); }}>{roles.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</td>
          <td className="whitespace-nowrap">{u.last_login_at ? dateTime(u.last_login_at) : tx("settings.hali_kirmagan")}</td><td><Badge tone={u.is_active ? "green" : "gray"}>{u.is_active ? tx("common.faol") : tx("common.ochirilgan")}</Badge></td>
          <td>{!lock && <div className="flex justify-end gap-1"><Button small v="ghost" onClick={async () => (await ask({ title: tx("settings.parolni_tiklash"), text: tx("settings.uchun_vaqtinchalik_parol_yaratiladi_eski", { 0: u.full_name }), ok: tx("settings.parolni_tiklash") })) && reset.mutate(u)}>{tx("settings.parolni_tiklash")}</Button><Button small v="ghost" onClick={async () => (u.is_active ? await ask({ title: tx("settings.kirishni_ochirish"), text: tx("settings.tizimga_kira_olmaydi_telegram_xabarlari", { 0: u.full_name }), ok: tx("common.ochirish"), danger: true }) : true) && patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? tx("common.ochirish") : tx("settings.yoqish")}</Button></div>}</td></tr>); })}</tbody></Tbl>}</Query>
      {add && <Dialog title={tx("settings.foydalanuvchi_qoshish")} onClose={() => setAdd(false)}><Form submit={tx("common.qoshish")} onCancel={() => setAdd(false)} onSubmit={async (v) => { const r = await api.post<OrgUser & { temporary_password: string }>("/users", v); refresh("users"); setAdd(false); setTemp({ who: r.full_name, p: r.temporary_password }); }}>
        <Field label={tx("common.f_i_sh")} name="full_name">{(p) => <input {...p} required />}</Field><Field label="Email" name="email">{(p) => <input {...p} type="email" required />}</Field><Field label={tx("common.rol")} name="role" hint={tx("settings.menejer_hodisa_va_davomat_hr")}>{(p) => <select {...p} defaultValue="manager">{roles.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</Field>
      </Form></Dialog>}
      {temp && <Dialog title={tx("settings.vaqtinchalik_parol")} onClose={() => setTemp(null)}><p className="mb-3">{rich("settings.uchun", { 0: temp.who })}</p><p className="rounded-ctl border border-line bg-surface px-3 py-2"><code className="text-[1.125rem] select-all">{temp.p}</code></p><div className="mt-3"><Notice tone="amber">{tx("settings.parol_faqat_hozir_korsatiladi_uni")}</Notice></div></Dialog>}
    </Panel>
  );
}
