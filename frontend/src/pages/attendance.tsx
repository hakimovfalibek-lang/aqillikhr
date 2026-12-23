import { rich, tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, dateTime, fromInput, hours, time, todayISO, toInput } from "../lib/format";
import { useEmployees, useFilters } from "../lib/hooks";
import { METHOD, PRESENCE, VERIFY } from "../lib/labels";
import type { Attendance, BoardRow, Page } from "../lib/types";
import { Badge, Button, DateRange, Dialog, Empty, Field, Form, LinkButton, PageHead, Pager, Panel, Query, Tabs, useAct, useRefresh, useUI, Tbl, Th } from "../ui";

const KEYS = ["attendance", "board", "dashboard"];

export default function AttendancePage() {
  const { can } = useAuth(), f = useFilters(), [add, setAdd] = useState(false), tab = f.get("tab") === "tarix" ? "tarix" : "bugun";
  const d0 = f.get("date_from") || todayISO(-30), d1 = f.get("date_to") || todayISO();
  const xls = useAct(() => api.download("/attendance/export.xlsx" + qs({ date_from: d0, date_to: d1 })));
  return (
    <>
      <PageHead title={tx("common.davomat")} text={tx("attendance.ish_haqi_faqat_tasdiqlangan_yozuvlardan")}>
        <Button busy={xls.isPending} onClick={() => xls.mutate()}><FileSpreadsheet size={18} />Excel</Button>
        {can("attendance.manage") && <Button onClick={() => setAdd(true)}><Plus size={18} />{tx("attendance.otgan_kunni_kiritish")}</Button>}
        {can("faceid.operate") && <LinkButton v="primary" to="/face-id">{tx("common.face_id_terminal")}</LinkButton>}
      </PageHead>
      <Tabs label={tx("attendance.davomat_korinishi")} value={tab} items={[["bugun", tx("attendance.bugun")], ["tarix", tx("common.tarix")]]} onChange={(t) => f.set({ tab: t === "tarix" ? t : null })} />
      {tab === "bugun" ? <Board /> : <History d0={d0} d1={d1} />}
      {add && <Add onClose={() => setAdd(false)} />}
    </>
  );
}

function Board() {
  const { can } = useAuth(), { ask } = useUI(), q = useQuery({ queryKey: ["board"], queryFn: () => api.get<BoardRow[]>("/attendance/board"), refetchInterval: 30_000 });
  const clock = useAct((a: { employee_id: string; action: "in" | "out" }) => api.post<Attendance>("/attendance/clock", a), { ok: (r) => `${r.employee}: ${r.check_out_at ? tx("attendance.chiqish") + time(r.check_out_at) : tx("attendance.kirish") + time(r.check_in_at)}`, keys: KEYS });
  return (
    <Panel flush>
      <Query q={q}>{(rows) => rows.length === 0 ? <Empty title={tx("attendance.faol_xodim_yoq")} action={can("employees.manage") && <LinkButton to="/xodimlar">{tx("common.xodim_qoshish")}</LinkButton>} /> : (
        <Tbl><thead><tr><th>{tx("common.xodim")}</th><th>{tx("common.smena")}</th><th>{tx("common.holat")}</th><th>{tx("common.kirish")}</th><th>{tx("common.chiqish")}</th><th>{tx("attendance.usul")}</th>{can("attendance.manage") && <th />}</tr></thead>
          <tbody>{rows.map((r) => { const x = r.record, on = r.state === "working" || r.state === "late"; return (
            <tr key={r.employee_id}><td><Link className="font-medium hover:underline" to={`/xodimlar/${r.employee_id}`}>{r.employee}</Link><span className="block text-[0.875rem] text-ink-3">{r.code}{r.position && `, ${r.position}`}</span></td>
              <td className={r.shift ? "" : "text-ink-3"}>{r.shift ?? tx("common.belgilanmagan")}</td><td><Badge of={PRESENCE} k={r.state} />{x && x.verification === "pending" && <span className="mt-1 block"><Badge of={VERIFY} k="pending" /></span>}</td>
              <td >{time(x?.check_in_at)}{!!x?.late_minutes && <span className="block text-[0.8125rem] text-amber-dark">{rich("attendance.daq_kech", { 0: x.late_minutes })}</span>}</td><td >{time(x?.check_out_at)}</td><td>{x ? METHOD[x.check_in_method] : "—"}</td>
              {can("attendance.manage") && <td className="text-right"><Button small busy={clock.isPending && clock.variables.employee_id === r.employee_id} onClick={async () => (await ask({ title: on ? tx("attendance.chiqishni_qayd_etish") : tx("attendance.kirishni_qayd_etish"), text: tx("attendance.uchun_hozirgi_vaqt_yoziladi_usul", { 0: r.employee, 1: time(new Date().toISOString()) }), ok: on ? tx("attendance.chiqishni_yozish") : tx("attendance.kirishni_yozish") })) && clock.mutate({ employee_id: r.employee_id, action: on ? "out" : "in" })}>{on ? tx("common.chiqish") : tx("common.kirish")}</Button></td>}</tr>); })}</tbody></Tbl>)}
      </Query>
    </Panel>
  );
}

function History({ d0, d1 }: { d0: string; d1: string }) {
  const f = useFilters(), { can } = useAuth(), { ask } = useUI(), emps = useEmployees(), [fix, setFix] = useState<Attendance | null>(null), [log, setLog] = useState<Attendance | null>(null), [reject, setReject] = useState<Attendance | null>(null);
  const url = "/attendance" + qs({ date_from: d0, date_to: d1, employee_id: f.get("employee_id"), verification: f.get("verification"), late: f.get("late"), sort: f.get("sort"), order: f.get("order"), page: f.get("page") });
  const q = useQuery({ queryKey: ["attendance", url], queryFn: () => api.get<Page<Attendance>>(url), placeholderData: keepPreviousData });
  const ok = useAct((id: string) => api.post(`/attendance/${id}/verify`, { verification: "verified" }), { ok: tx("attendance.davomat_tasdiqlandi"), keys: KEYS });
  const many = useAct((ids: string[]) => api.post<{ verified: number }>("/attendance/verify-many", { ids }), { ok: (r) => tx("attendance.ta_yozuv_tasdiqlandi", { 0: r.verified }), keys: KEYS });
  const manage = can("attendance.manage"), wait = q.data?.items.filter((r) => r.verification === "pending" && r.check_out_at) ?? [];
  return (
    <Panel flush>
      {manage && wait.length > 1 && <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-amber-soft px-4 py-3"><p>{rich("attendance.shu_sahifada_ta_yozuv_tasdigingizni", { 0: wait.length })}</p><Button small busy={many.isPending} onClick={async () => (await ask({ title: tx("attendance.ta_yozuvni_tasdiqlash", { 0: wait.length }), text: tx("attendance.bu_xodimlar_shu_kunlari_haqiqatan", { 0: [...new Set(wait.map((r) => r.employee))].join(", ") }), ok: tx("common.tasdiqlash") })) && many.mutate(wait.map((r) => r.id))}>{tx("attendance.hammasini_tasdiqlash")}</Button></div>}
      <div className="filters">
        <DateRange from={d0} to={d1} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} />
        <select className="ctl" aria-label={tx("common.xodim")} value={f.get("employee_id")} onChange={(e) => f.set({ employee_id: e.target.value })}><option value="">{tx("attendance.barcha_xodimlar")}</option>{emps.data?.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}</select>
        <select className="ctl" aria-label={tx("attendance.tasdiq_holati")} value={f.get("verification")} onChange={(e) => f.set({ verification: e.target.value })}><option value="">{tx("attendance.tasdiq_holati")}</option>{Object.entries(VERIFY).map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>
        <label className="flex min-h-10 items-center gap-2"><input type="checkbox" className="size-4 accent-blue" checked={f.get("late") === "true"} onChange={(e) => f.set({ late: e.target.checked ? "true" : null })} />{tx("attendance.faqat_kechikkanlar")}</label>
      </div>
      <Query q={q}>{(d) => d.items.length === 0 ? <Empty title={tx("attendance.bu_oraliqda_yozuv_yoq")}>{tx("attendance.sana_yoki_filtrni_ozgartiring")}</Empty> : (
        <><Tbl><thead><tr><Th k="date" f={f}>{tx("common.sana")}</Th><Th k="employee" f={f} first="asc">{tx("common.xodim")}</Th><Th k="in" f={f}>{tx("common.kirish")}</Th><Th k="out" f={f}>{tx("common.chiqish")}</Th><Th k="regular" f={f} className="r">{tx("attendance.oddiy")}</Th><Th k="overtime" f={f} className="r">{tx("common.qoshimcha")}</Th><Th k="status" f={f} first="asc">{tx("common.holat")}</Th>{manage && <th />}</tr></thead>
          <tbody>{d.items.map((r) => (
            <tr key={r.id}><td className="whitespace-nowrap">{date(r.work_date)}</td><td>{r.employee}<span className="block text-[0.875rem] text-ink-3">{r.shift ?? tx("attendance.smenasiz")}</span></td>
              <td >{time(r.check_in_at)}<span className="block text-[0.8125rem] text-ink-3">{METHOD[r.check_in_method]}</span>{r.late_minutes > 0 && <span className="block text-[0.8125rem] text-amber-dark">{rich("attendance.daq_kech", { 0: r.late_minutes })}</span>}</td>
              <td >{r.missing_checkout ? <span className="font-sans text-orange-dark">{tx("attendance.chiqish_yoq")}</span> : time(r.check_out_at)}{r.check_out_method && <span className="block text-[0.8125rem] text-ink-3">{METHOD[r.check_out_method]}</span>}</td>
              <td className="r">{r.check_out_at ? hours(r.regular_minutes) : "—"}</td><td className="r">{r.overtime_minutes ? hours(r.overtime_minutes) : "—"}</td>
              <td><Badge of={VERIFY} k={r.verification} />{r.corrections > 0 && <button type="button" className="link mt-1 block text-[0.8125rem]" onClick={() => setLog(r)}>{rich("attendance.ta_ozgarish", { 0: r.corrections })}</button>}</td>
              {manage && <td><div className="flex justify-end gap-1.5">{r.verification !== "verified" && <Button small busy={ok.isPending && ok.variables === r.id} onClick={async () => (await ask({ title: tx("attendance.davomatni_tasdiqlash"), text: tx("attendance.tasdiqlangach_ish_haqiga_kiradi", { 0: r.employee, 1: date(r.work_date) }), ok: tx("common.tasdiqlash") })) && ok.mutate(r.id)}>{tx("common.tasdiqlash")}</Button>}{r.verification !== "rejected" && <Button small v="ghost" onClick={() => setReject(r)}>{tx("common.rad_etish")}</Button>}<Button small v="ghost" onClick={() => setFix(r)}>{tx("attendance.tuzatish")}</Button></div></td>}</tr>))}</tbody></Tbl>
          <Pager d={d} onPage={(p) => f.set({ page: String(p) })} /></>)}
      </Query>
      {fix && <Fix r={fix} onClose={() => setFix(null)} />}{log && <Log r={log} onClose={() => setLog(null)} />}{reject && <Reject r={reject} onClose={() => setReject(null)} />}
    </Panel>
  );
}

function Fix({ r, onClose }: { r: Attendance; onClose: () => void }) {
  const refresh = useRefresh(), { toast } = useUI();
  return (
    <Dialog title={tx("attendance.tuzatish_2", { 0: r.employee })} onClose={onClose}>
      <Form submit={tx("attendance.tuzatishni_saqlash")} onCancel={onClose} onSubmit={async (v) => { await api.put(`/attendance/${r.id}`, { check_in_at: fromInput(v.check_in_at), check_out_at: fromInput(v.check_out_at), reason: v.reason }); refresh(...KEYS); toast(tx("attendance.davomat_tuzatildi")); onClose(); }}>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.kirish")} name="check_in_at">{(p) => <input {...p} type="datetime-local" required defaultValue={toInput(r.check_in_at)} />}</Field><Field label={tx("common.chiqish")} name="check_out_at">{(p) => <input {...p} type="datetime-local" defaultValue={toInput(r.check_out_at)} />}</Field></div>
        <Field label={tx("common.sabab")} name="reason" hint={tx("attendance.eski_va_yangi_qiymat_sizning")}>{(p) => <textarea {...p} rows={2} minLength={5} required />}</Field>
      </Form>
    </Dialog>
  );
}
function Reject({ r, onClose }: { r: Attendance; onClose: () => void }) {
  const refresh = useRefresh(), { toast } = useUI();
  return <Dialog title={tx("attendance.davomatni_rad_etish")} onClose={onClose}><p className="mb-4 text-ink-2">{r.employee}{rich("attendance.rad_etilgan_yozuv_ish_haqiga", { 0: date(r.work_date) })}</p><Form danger submit={tx("common.rad_etish")} onCancel={onClose} onSubmit={async (v) => { await api.post(`/attendance/${r.id}/verify`, { verification: "rejected", reason: v.reason }); refresh(...KEYS); toast(tx("common.yozuv_rad_etildi")); onClose(); }}><Field label={tx("common.sabab")} name="reason">{(p) => <textarea {...p} rows={2} required />}</Field></Form></Dialog>;
}
interface Correction { id: string; before: Record<string, string>; after: Record<string, string>; reason: string; user: string | null; created_at: string }
function Log({ r, onClose }: { r: Attendance; onClose: () => void }) {
  const q = useQuery({ queryKey: ["corrections", r.id], queryFn: () => api.get<Correction[]>(`/attendance/${r.id}/corrections`) });
  const show = (o: Correction["before"]) => [o.check_in_at && tx("attendance.dan", { 0: dateTime(o.check_in_at), 1: o.check_out_at ? time(o.check_out_at) + tx("attendance.gacha") : tx("attendance.chiqishsiz") }), o.verification && VERIFY[o.verification].text.toLowerCase()].filter(Boolean).join(", ");
  return <Dialog title={tx("attendance.ozgarishlar", { 0: r.employee })} onClose={onClose}><Query q={q} rows={3}>{(xs) => <ol className="space-y-4">{xs.map((x) => <li key={x.id}><p className="font-medium">{x.reason}</p><p className="text-ink-2">{rich("attendance.oldin", { 0: show(x.before) })}</p><p className="text-ink-2">{rich("attendance.keyin", { 0: show(x.after) })}</p><p className="text-[0.8125rem] text-ink-3">{x.user}, {dateTime(x.created_at)}</p></li>)}</ol>}</Query></Dialog>;
}
function Add({ onClose }: { onClose: () => void }) {
  const emps = useEmployees(), refresh = useRefresh(), { toast } = useUI();
  return (
    <Dialog title={tx("attendance.otgan_kun_davomatini_kiritish")} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (v) => { await api.post("/attendance", { employee_id: v.employee_id, check_in_at: fromInput(v.check_in_at), check_out_at: fromInput(v.check_out_at), reason: v.reason }); refresh(...KEYS); toast(tx("attendance.davomat_kiritildi")); onClose(); }}>
        <Field label={tx("common.xodim")} name="employee_id">{(p) => <select {...p} required defaultValue=""><option value="" disabled>{tx("common.tanlang")}</option>{emps.data?.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}</select>}</Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.kirish")} name="check_in_at">{(p) => <input {...p} type="datetime-local" required max={toInput(new Date().toISOString())} />}</Field><Field label={tx("common.chiqish")} name="check_out_at">{(p) => <input {...p} type="datetime-local" max={toInput(new Date().toISOString())} />}</Field></div>
        <Field label={tx("common.sabab")} name="reason" hint={tx("attendance.masalan_terminal_ishlamagan")}>{(p) => <textarea {...p} rows={2} minLength={5} required />}</Field>
      </Form>
    </Dialog>
  );
}
