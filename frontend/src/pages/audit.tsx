import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, qs } from "../lib/api";
import { dateTime } from "../lib/format";
import { useFilters, useSearchBox } from "../lib/hooks";
import type { AuditRow, Page } from "../lib/types";
import { Button, Dialog, Empty, Facts, PageHead, Pager, Panel, Query, Tbl } from "../ui";

const GROUPS: [string, string][] = [["event", tx("common.hodisalar")], ["evidence", tx("audit.dalil_korish")], ["attendance", tx("common.davomat")], ["biometrics", tx("audit.biometriya")], ["faceid", tx("common.face_id")], ["payroll", tx("common.ish_haqi")], ["employee", tx("common.xodimlar")], ["document", tx("common.hujjatlar")], ["camera", tx("common.kameralar")], ["user", tx("common.foydalanuvchilar")], ["auth", tx("common.kirish")], ["apikey", tx("audit.kalitlar")], ["telegram", "Telegram"], ["onec", "1C"], ["org", tx("common.tashkilot")]];

export default function Audit() {
  const f = useFilters(), search = useSearchBox(f.get("q"), (v) => f.set({ q: v })), [row, setRow] = useState<AuditRow | null>(null);
  const url = "/audit-logs" + qs({ action: f.get("action"), q: f.get("q"), page: f.get("page") }), q = useQuery({ queryKey: ["audit", url], queryFn: () => api.get<Page<AuditRow>>(url), placeholderData: keepPreviousData });
  return (
    <>
      <PageHead title={tx("common.audit_jurnali")} text={tx("audit.kim_qachon_nima_qilgani_yozuvlarni")} />
      <Panel flush>
        <div className="filters"><input {...search} type="search" className="ctl" placeholder={tx("audit.foydalanuvchi_yoki_amal")} aria-label={tx("common.qidirish")} /><select className="ctl" aria-label={tx("common.bolim")} value={f.get("action")} onChange={(e) => f.set({ action: e.target.value })}><option value="">{tx("audit.barcha_bolimlar")}</option>{GROUPS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></div>
        <Query q={q}>{(d) => d.items.length === 0 ? <Empty title={tx("audit.yozuv_topilmadi")} /> : <><Tbl><thead><tr><th>{tx("common.vaqti")}</th><th>{tx("audit.kim")}</th><th>{tx("audit.nima_qildi")}</th><th>{tx("audit.qayerdan")}</th><th /></tr></thead><tbody>{d.items.map((r) => <tr key={r.id}><td className="whitespace-nowrap">{dateTime(r.created_at)}</td><td>{r.actor}</td><td>{r.summary}</td><td className="text-ink-3">{r.channel === "telegram" ? "Telegram" : r.ip ?? "—"}</td><td className="text-right">{!!r.changes && Object.keys(r.changes).length > 0 && <Button small v="ghost" onClick={() => setRow(r)}>{tx("audit.tafsilot")}</Button>}</td></tr>)}</tbody></Tbl><Pager d={d} onPage={(p) => f.set({ page: String(p) })} /></>}</Query>
      </Panel>
      {row && <Dialog wide title={row.summary} onClose={() => setRow(null)}><Facts items={[[tx("common.vaqti"), dateTime(row.created_at)], [tx("audit.kim"), row.actor], [tx("audit.amal_kodi"), <code>{row.action}</code>]]} /><pre className="mt-4 max-h-80 overflow-auto rounded-ctl bg-surface p-3 text-[0.8125rem] whitespace-pre-wrap">{JSON.stringify(row.changes, null, 2)}</pre></Dialog>}
    </>
  );
}
