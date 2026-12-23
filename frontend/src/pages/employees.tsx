import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { som, todayISO } from "../lib/format";
import { useFilters, useSearchBox, useShifts, useWarehouses } from "../lib/hooks";
import { EMP_STATUS } from "../lib/labels";
import type { Employee } from "../lib/types";
import { Badge, Button, Dialog, Empty, Field, Form, Notice, nul, PageHead, Panel, Query, useRefresh, useUI, Tbl, Th } from "../ui";
import { Converted, days, PayFields } from "../ui/pay";
import { UnitSelect, useUnits } from "../ui/finance";

const sorted = (xs: Employee[], k: string, order: string) => (!k ? xs : [...xs].sort((a, b) => {
  const x = a[k as keyof Employee] ?? "", y = b[k as keyof Employee] ?? "", d = ["daily_rate", "month_pay", "days"].includes(k) ? num(a, k) - num(b, k) : String(x).localeCompare(String(y));
  return order === "asc" ? d : -d;
}));

const num = (e: Employee, k: string) => (k === "days" ? Number(e.days?.days_worked ?? 0) : Number(e[k as "daily_rate" | "month_pay"] ?? 0));

export default function Employees() {
  const { can } = useAuth(), f = useFilters(), nav = useNavigate(), [add, setAdd] = useState(false), wh = useWarehouses();
  const status = f.sp.has("status") ? f.get("status") : "active";
  const url = "/employees" + qs({ q: f.get("q"), status: status === "all" ? "" : status, warehouse_id: f.get("warehouse_id") });
  const q = useQuery({ queryKey: ["employees", url], queryFn: () => api.get<Employee[]>(url), placeholderData: keepPreviousData });
  const search = useSearchBox(f.get("q"), (v) => f.set({ q: v })), pay = can("salary.view");
  return (
    <>
      <PageHead title={tx("common.xodimlar")}>{can("employees.manage") && <Button v="primary" onClick={() => setAdd(true)}><Plus size={18} />{tx("common.xodim_qoshish")}</Button>}</PageHead>
      <Panel flush>
        <div className="filters"><input {...search} type="search" className="ctl" placeholder={tx("employees.ism_kod_lavozim")} aria-label={tx("common.qidirish")} />
          <select className="ctl" aria-label={tx("common.ombor")} value={f.get("warehouse_id")} onChange={(e) => f.set({ warehouse_id: e.target.value })}><option value="">{tx("common.barcha_omborlar")}</option>{wh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>
          <select className="ctl" aria-label={tx("common.holat")} value={status} onChange={(e) => f.set({ status: e.target.value })}>{Object.entries(EMP_STATUS).map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}<option value="all">{tx("common.hammasi")}</option></select></div>
        <Query q={q}>{(xs) => xs.length === 0 ? (f.get("q") || f.get("warehouse_id") || status !== "active" ? <Empty title={tx("employees.mos_xodim_topilmadi")} /> : <Empty title={tx("employees.xodim_qoshilmagan")} action={can("employees.manage") && <Button v="primary" onClick={() => setAdd(true)}>{tx("common.xodim_qoshish")}</Button>}>{tx("employees.davomat_va_ish_haqi_xodimlar")}</Empty>) : (
          <Tbl><thead><tr><Th k="full_name" f={f} first="asc">{tx("common.xodim")}</Th><Th k="department" f={f} first="asc">{tx("common.bolim")}</Th><Th k="warehouse" f={f} first="asc">{tx("common.ombor")}</Th><Th k="shift" f={f} first="asc">{tx("common.smena")}</Th><Th k="days" f={f} className="r">{tx("pay.worked_col")}</Th>{pay && <><Th k="daily_rate" f={f} className="r">{tx("pay.daily")}</Th><Th k="month_pay" f={f} className="r">{tx("pay.month_col")}</Th></>}<Th k="status" f={f} first="asc">{tx("common.holat")}</Th></tr></thead>
            <tbody>{sorted(xs, f.get("sort"), f.get("order")).map((e) => <tr key={e.id} data-link className="cursor-pointer" onClick={(x) => { if (!(x.target as HTMLElement).closest("a")) nav(`/xodimlar/${e.id}`); }}><td><Link className="font-medium hover:underline" to={`/xodimlar/${e.id}`}>{e.full_name}</Link><span className="block text-[0.875rem] text-ink-3">{e.code}{e.position && `, ${e.position}`}</span></td><td>{e.department ?? "—"}</td><td>{e.warehouse ?? "—"}</td><td>{e.shift ?? <span className="text-amber-dark">{tx("common.belgilanmagan")}</span>}</td><td className="r">{e.days ? <>{tx("pay.of_days", { 0: days(e.days.days_worked), 1: e.days.norm_days })}{Number(e.days.pending_days) > 0 && <span className="block text-[0.8125rem] text-amber-dark">{tx("pay.n_pending", { 0: days(e.days.pending_days) })}</span>}</> : "—"}</td>{pay && <><td className="r">{e.daily_rate ? <>{som(e.daily_rate)}{e.pay_mode === "monthly_by_days" && <span className="block text-[0.8125rem] text-ink-3">{tx("pay.of_monthly", { 0: som(e.monthly_salary!) })}</span>}{e.converted && <span className="mt-1 block"><Converted /></span>}</> : <span className="text-amber-dark">{tx("employees.kiritilmagan")}</span>}</td><td className="r font-medium">{e.daily_rate && e.month_pay != null ? som(e.month_pay) : "—"}</td></>}<td><Badge of={EMP_STATUS} k={e.status} /></td></tr>)}</tbody></Tbl>)}
        </Query>
      </Panel>
      {add && <EmployeeForm onClose={() => setAdd(false)} />}
    </>
  );
}

export function EmployeeForm({ e, onClose }: { e?: Employee; onClose: () => void }) {
  const wh = useWarehouses(), sh = useShifts(), refresh = useRefresh(), { toast } = useUI(), { can } = useAuth(), me = useMe(), units = useUnits(me.org.is_demo), [st, setSt] = useState(e?.status ?? "active");
  return (
    <Dialog wide title={e ? tx("employees.xodimni_tahrirlash") : tx("common.xodim_qoshish")} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (v) => {
        const b: Record<string, unknown> = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, nul(x)]));
        await (e ? api.put(`/employees/${e.id}`, b) : api.post("/employees", b));
        refresh("employees", "employee", "board", "dashboard"); toast(tx("employees.xodim_saqlandi")); onClose();
      }}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={tx("common.f_i_sh")} name="full_name" className="sm:col-span-2">{(p) => <input {...p} required maxLength={150} defaultValue={e?.full_name} />}</Field>
          <Field label={tx("employees.tabel_raqami")} name="code">{(p) => <input {...p} required maxLength={40} defaultValue={e?.code} />}</Field>
          <Field label={tx("employees.lavozim")} name="position">{(p) => <input {...p} maxLength={100} defaultValue={e?.position ?? ""} />}</Field>
          <Field label={tx("common.bolim")} name="department">{(p) => <input {...p} maxLength={100} defaultValue={e?.department ?? ""} />}</Field>
          <Field label={tx("common.telefon")} name="phone">{(p) => <input {...p} type="tel" maxLength={40} defaultValue={e?.phone ?? ""} placeholder="+998 90 123 45 67" />}</Field>
          <Field label={tx("common.ombor")} name="warehouse_id">{(p) => <select {...p} key={wh.data?.length} defaultValue={e?.warehouse_id ?? ""}><option value="">{tx("common.belgilanmagan")}</option>{wh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>}</Field>
          <Field label={tx("common.smena")} name="shift_id" hint={sh.data?.length === 0 ? tx("employees.smenalar_sozlamalar_bolimida_qoshiladi") : tx("employees.kechikish_va_qoshimcha_ish_shundan")}>{(p) => <select {...p} key={sh.data?.length} defaultValue={e?.shift_id ?? ""}><option value="">{tx("common.belgilanmagan")}</option>{sh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>}</Field>
          {me.org.is_demo && units.data && <Field label={tx("employees.moliyaviy_bolinma")} name="finance_unit_id" hint={tx("employees.ish_haqi_xarajati_shu_bolinmaga")}>{(p) => <UnitSelect {...p} units={units.data!} value={e?.finance_unit_id ?? ""} />}</Field>}
          <Field label={tx("employees.ishga_kirgan_sana")} name="hired_on">{(p) => <input {...p} type="date" defaultValue={e?.hired_on ?? todayISO()} />}</Field>
          {e ? <Field label={tx("common.holat")} name="status">{(p) => <select {...p} value={st} onChange={(x) => setSt(x.target.value)}>{Object.entries(EMP_STATUS).map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>}</Field> : can("salary.view") && <PayFields hint={tx("employees.ishga_kirgan_sanadan_kuchga_kiradi")} />}
        </div>
        {e && st === "terminated" && e.status !== "terminated" && <Notice tone="amber">{tx("employees.saqlansa_xodimning_face_id_shabloni")}</Notice>}
      </Form>
    </Dialog>
  );
}
