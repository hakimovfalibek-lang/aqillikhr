import { tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, som, todayISO } from "../lib/format";
import { PERIOD_STATUS } from "../lib/labels";
import type { Period, PeriodFull } from "../lib/types";
import { Badge, Button, Dialog, Empty, Field, Form, PageHead, Panel, Query, useRefresh, Tbl } from "../ui";

const MONTHS = [tx("payroll.yanvar"), tx("payroll.fevral"), tx("payroll.mart"), tx("payroll.aprel"), tx("payroll.may"), tx("payroll.iyun"), tx("payroll.iyul"), tx("payroll.avgust"), tx("payroll.sentabr"), tx("payroll.oktabr"), tx("payroll.noyabr"), tx("payroll.dekabr")];

export default function Payroll() {
  const { can } = useAuth(), nav = useNavigate(), refresh = useRefresh(), [add, setAdd] = useState(false), q = useQuery({ queryKey: ["periods"], queryFn: () => api.get<Period[]>("/payroll/periods") });
  const t = todayISO(), first = t.slice(0, 8) + "01";
  return (
    <>
      <PageHead title={tx("common.ish_haqi")} text={tx("payroll.intro")}>{can("payroll.manage") && <Button v="primary" onClick={() => setAdd(true)}><Plus size={18} />{tx("common.davr_yaratish")}</Button>}</PageHead>
      <Panel flush><Query q={q}>{(xs) => xs.length === 0 ? <Empty title={tx("payroll.davr_yaratilmagan")} action={can("payroll.manage") && <Button v="primary" onClick={() => setAdd(true)}>{tx("common.davr_yaratish")}</Button>}>{tx("payroll.davr_yaratilishi_bilan_tasdiqlangan_davomat")}</Empty> : <Tbl><thead><tr><th>{tx("common.davr")}</th><th>{tx("payroll.sanalar")}</th><th className="r">{tx("common.xodimlar")}</th><th className="r">{tx("common.jami")}</th><th>{tx("common.holat")}</th></tr></thead><tbody>{xs.map((p) => <tr key={p.id} data-link className="cursor-pointer" onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) nav(`/ish-haqi/${p.id}`); }}><td><Link className="font-medium hover:underline" to={`/ish-haqi/${p.id}`}>{p.name}</Link></td><td className="whitespace-nowrap">{date(p.start_date)} – {date(p.end_date)}</td><td className="r">{p.employees}</td><td className="r font-medium">{som(p.total)}</td><td><Badge of={PERIOD_STATUS} k={p.status} /></td></tr>)}</tbody></Tbl>}</Query></Panel>
      {add && <Dialog title={tx("payroll.yangi_davr")} onClose={() => setAdd(false)}><Form submit={tx("payroll.yaratish_va_hisoblash")} onCancel={() => setAdd(false)} onSubmit={async (v) => { const p = await api.post<PeriodFull>("/payroll/periods", v); refresh("periods", "dashboard"); nav(`/ish-haqi/${p.id}`); }}>
        <Field label={tx("common.nomi")} name="name">{(p) => <input {...p} required minLength={2} maxLength={100} defaultValue={`${MONTHS[Number(t.slice(5, 7)) - 1]} ${t.slice(0, 4)}`} />}</Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.boshlanishi")} name="start_date">{(p) => <input {...p} type="date" required defaultValue={first} />}</Field><Field label={tx("common.tugashi")} name="end_date">{(p) => <input {...p} type="date" required defaultValue={t} />}</Field></div>
        <p className="text-[0.875rem] text-ink-2">{tx("pay.period_hint")}</p>
      </Form></Dialog>}
    </>
  );
}
