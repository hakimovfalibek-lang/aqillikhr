import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { dayShort, when } from "../lib/format";
import { rich, tx } from "../lib/i18n";
import { EVENT_STATUS } from "../lib/labels";
import type { Dashboard } from "../lib/types";
import { Badge, Button, cx, Empty, Panel, Query, Tbl } from "./index";
import { Timeline } from "./timeline";

/** Hodisalar tahlili: bugungi 24 soat, 14 kunlik ustunlar va menejer qarorlari. */
export function DayAnalysis() {
  const { can } = useAuth(), q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard"), refetchInterval: 15_000 });
  return (
    <Query q={q} rows={8}>{(d) => (
      <div className="space-y-4">
        {d.timeline && <Timeline items={d.timeline} day={d.day} />}
        <div className="grid items-start gap-4 xl:grid-cols-[1.55fr_1fr]">
          {d.incidents && <Trend data={d.incidents.trend} />}
          {d.actions && <Panel title={tx("dashboard.menejer_qarorlari")} flush action={can("audit.view") && <Link className="link text-[0.875rem]" to="/audit">{tx("common.audit_jurnali")}</Link>}>{d.actions.length === 0 ? <Empty title={tx("dashboard.hali_qaror_chiqarilmagan")} /> : <ul className="divide-y divide-line">{d.actions.map((a) => <li key={a.id}><Link to={`/hodisalar/${a.event_id}`} className="block px-4 py-2.5 hover:bg-raised"><span className="flex flex-wrap items-center gap-x-2.5 gap-y-1"><b className="font-medium">№{a.number} {a.title}</b>{a.to ? <Badge of={EVENT_STATUS} k={a.to} /> : <Badge>{a.action === "note" ? tx("common.izoh") : tx("common.masul")}</Badge>}</span><span className="block truncate text-[0.875rem] text-ink-3">{a.user}, {when(a.at)}{a.note && `. ${a.note}`}</span></Link></li>)}</ul>}</Panel>}
        </div>
      </div>)}
    </Query>
  );
}

function Trend({ data }: { data: NonNullable<Dashboard["incidents"]>["trend"] }) {
  const [table, setTable] = useState(false), [hot, setHot] = useState<number | null>(null);
  const max = Math.max(...data.map((d) => d.total)), top = max <= 4 ? 4 : Math.ceil(max / 5) * 5, H = 170, sum = data.reduce((s, d) => s + d.total, 0);
  const h = hot !== null ? data[hot] : null;
  return (
    <Panel title={tx("dashboard.songgi_14_kundagi_hodisalar")} action={sum > 0 && <Button small v="ghost" onClick={() => setTable(!table)}>{table ? tx("common.grafik") : tx("common.jadval")}</Button>}>
      {sum === 0 ? <Empty title={tx("dashboard.14_kun_ichida_tekshiruv_talab")} /> : table ? (
        <div className="max-h-[260px] overflow-auto"><Tbl><thead><tr><th>{tx("common.kun")}</th><th className="r">{tx("common.kritik")}</th><th className="r">{tx("common.diqqat")}</th><th className="r">{tx("common.jami")}</th></tr></thead><tbody>{data.map((d) => <tr key={d.date}><td>{dayShort(d.date)}</td><td className="r">{d.critical}</td><td className="r">{d.total - d.critical}</td><td className="r">{d.total}</td></tr>)}</tbody></Tbl></div>
      ) : (
        <>
          <div className="mb-3 flex min-h-6 flex-wrap items-center gap-x-4 text-[0.875rem] text-ink-2">
            {h ? <span><b className="text-ink">{dayShort(h.date)}</b>{rich("dashboard.jami_kritik", { 0: h.total, 1: h.critical })}</span> : <><span className="inline-flex items-center gap-1.5"><i className="size-2.5 rounded-[2px] bg-orange" />{tx("common.kritik")}</span><span className="inline-flex items-center gap-1.5"><i className="size-2.5 rounded-[2px] bg-blue" />{tx("common.diqqat")}</span></>}
          </div>
          <div className="relative pl-7" style={{ height: H + 22 }} onMouseLeave={() => setHot(null)} role="img" aria-label={tx("dashboard.14_kunda_jami_ta_hodisa", { 0: sum })}>
            {[0, 0.5, 1].map((f) => <div key={f} className="absolute right-0 left-7 border-t border-line" style={{ top: H - f * H }}><span className="absolute -top-2.5 -left-7 w-5 text-right text-[0.8125rem] text-ink-3">{f * top}</span></div>)}
            <div className="absolute inset-y-0 right-0 left-7 flex">
              {data.map((d, i) => (
                <div key={d.date} className={cx("relative flex-1", hot === i && "bg-raised")} onMouseEnter={() => setHot(i)} onClick={() => setHot(i)}>
                  <div className="absolute inset-x-0 mx-auto flex w-[62%] max-w-6 flex-col justify-end gap-0.5" style={{ height: H }}>
                    {d.critical > 0 && <div className="rounded-t bg-orange" style={{ height: (d.critical / top) * H - (d.total > d.critical ? 2 : 0) }} />}
                    {d.total > d.critical && <div className={cx("bg-blue", d.critical === 0 && "rounded-t")} style={{ height: ((d.total - d.critical) / top) * H }} />}
                  </div>
                  <span className={cx("absolute bottom-0 text-[0.75rem] whitespace-nowrap text-ink-3", i === data.length - 1 ? "right-0" : "left-1/2 -translate-x-1/2", (data.length - 1 - i) % 2 !== 0 && "hidden", (data.length - 1 - i) % 4 !== 0 && "max-sm:hidden")}>{i === data.length - 1 ? tx("format.today") : dayShort(d.date)}</span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </Panel>
  );
}
