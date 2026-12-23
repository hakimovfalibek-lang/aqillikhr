import { rich, tx } from "../lib/i18n";
import { Link } from "react-router";
import { useAuth } from "../lib/auth";
import { useEmployees, useShifts } from "../lib/hooks";
import { DAYS } from "../lib/labels";
import { Empty, PageHead, Panel, Query } from "../ui";
import { Shifts } from "./settings";

/** Smena bir sutkada qanday joylashgani. Tungi smena yarim tundan o'tib, tasma boshida davom etadi. */
function Bar({ from, to }: { from: string; to: string }) {
  const h = (t: string) => Number(t.slice(0, 2)) + Number(t.slice(3, 5)) / 60, a = h(from), b = h(to), parts = b > a ? [[a, b]] : [[a, 24], [0, b]];
  return <div><div className="relative h-3 overflow-hidden rounded-[3px] bg-raised" aria-hidden="true">{parts.map(([x, y]) => <span key={x} className="absolute inset-y-0 bg-blue" style={{ left: `${(x / 24) * 100}%`, width: `${((y - x) / 24) * 100}%` }} />)}</div><div className="mt-1 flex justify-between text-[0.75rem] text-ink-3"><span>00:00</span><span>12:00</span><span>24:00</span></div></div>;
}
export default function ShiftsPage() {
  const { can } = useAuth(), q = useShifts(), emps = useEmployees(can("employees.view")), free = emps.data?.filter((e) => !e.shift_id) ?? [];
  return (
    <>
      <PageHead title={tx("common.smenalar")} text={tx("shifts.kechikish_qoshimcha_ish_va_smenada")} />
      <div className="space-y-4">
        <Query q={q}>{(xs) => xs.filter((s) => s.is_active).length === 0 ? <Panel><Empty title={tx("shifts.faol_smena_yoq")} /></Panel> : <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{xs.filter((s) => s.is_active).map((s) => { const own = emps.data?.filter((e) => e.shift_id === s.id) ?? []; return (
          <Panel key={s.id} title={s.name} action={<span className="num text-[1.125rem]">{s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}</span>}>
            <Bar from={s.start_time} to={s.end_time} />
            <p className="mt-3 text-[0.875rem] text-ink-2">{s.work_days.length === 7 ? tx("common.har_kuni") : s.work_days.map((d) => DAYS[d - 1]).join(", ")}{rich("shifts.tanaffus_daq_kechikishga_daq", { 0: s.break_minutes, 1: s.grace_minutes })}</p>
            {emps.data && <><p className="mt-3 mb-1 text-[0.875rem] text-ink-3">{rich("shifts.xodim", { 0: own.length })}</p><ul className="flex flex-wrap gap-1.5">{own.map((e) => <li key={e.id}><Link to={`/xodimlar/${e.id}`} className="inline-block rounded-[4px] bg-raised px-2 py-1 text-[0.8125rem] hover:bg-line">{e.full_name}</Link></li>)}</ul></>}
          </Panel>); })}
          {free.length > 0 && <Panel title={tx("shifts.smenasi_belgilanmagan")}><ul className="flex flex-wrap gap-1.5">{free.map((e) => <li key={e.id}><Link to={`/xodimlar/${e.id}`} className="inline-block rounded-[4px] bg-amber-soft px-2 py-1 text-[0.8125rem]">{e.full_name}</Link></li>)}</ul></Panel>}
        </div>}</Query>
        {can("employees.manage") && <Shifts />}
      </div>
    </>
  );
}
