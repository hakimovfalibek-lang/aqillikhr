import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileDown, Plus } from "lucide-react";
import { useState } from "react";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, group, som } from "../lib/format";
import { useSearchBox } from "../lib/hooks";
import { EXPENSE, FIN_ORIGIN, FIN_STATUS, INCOME } from "../lib/labels";
import type { FinEntries, FinEntryFull } from "../lib/types";
import { Badge, Button, cx, Empty, PageHead, Pager, Panel, Query, Tbl, Th, useAct } from "../ui";
import { Bars, DemoNote, EntryDialog, EntryForm, FinFilters, unitNames, useFin } from "../ui/finance";

export default function EntriesPage({ kind }: { kind: "income" | "expense" }) {
  const { can } = useAuth(), { f, range, unit } = useFin(), [form, setForm] = useState<FinEntryFull | "new" | null>(null), income = kind === "income", cats = income ? INCOME : EXPENSE;
  const url = "/finance/entries" + qs({ kind, ...range, unit, status: f.sp.getAll("status"), category: f.get("category"), origin: f.get("origin"), q: f.get("q"), sort: f.get("sort"), order: f.get("order"), page: f.get("page") });
  const q = useQuery({ queryKey: ["finance", url], queryFn: () => api.get<FinEntries>(url), placeholderData: keepPreviousData }), search = useSearchBox(f.get("q"), (v) => f.set({ q: v }));
  const xl = useAct(() => api.download("/finance/export/entries.xlsx" + qs({ kind, ...range, unit }))), st = f.get("status"), all = Object.values(q.data?.counts ?? {}).reduce((a, x) => a + x.count, 0);
  return (
    <>
      <PageHead title={income ? tx("common.daromadlar") : tx("common.xarajatlar")} text={income ? tx("entries.faqat_tasdiqlangan_daromad_moliyaviy_natijaga") : tx("entries.faqat_tasdiqlangan_xarajat_moliyaviy_natijaga")}>
        <Button busy={xl.isPending} onClick={() => xl.mutate()}><FileDown size={17} />Excel</Button>{can("finance.manage") && <Button v="primary" onClick={() => setForm("new")}><Plus size={18} />{income ? tx("entries.namuna_daromad") : tx("entries.namuna_xarajat")}</Button>}
      </PageHead>
      <FinFilters />
      <Query q={q} rows={10}>{(d) => (
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_300px]">
          <div className="min-w-0">
            <div role="group" aria-label={tx("common.holat")} className="mb-3 flex gap-2 overflow-x-auto pb-1">{[["", tx("common.hammasi"), all] as const, ...Object.entries(FIN_STATUS).map(([k, v]) => [k, v.text, d.counts[k]?.count ?? 0] as const)].map(([k, t, n]) => <button key={k} type="button" aria-pressed={st === k} onClick={() => f.set({ status: k || null })} className={cx("min-h-9 shrink-0 rounded-ctl border px-3 text-[0.875rem]", st === k ? "border-blue bg-blue-soft text-ink" : "border-line text-ink-2 hover:bg-raised")}>{t} <span className="text-ink-3">{n}</span></button>)}</div>
            <Panel flush>
              <div className="filters"><input type="search" className="ctl" placeholder={tx("entries.izoh_yoki_f_raqam")} aria-label={tx("common.qidirish")} {...search} />
                <select className="ctl" aria-label={tx("common.turkum")} value={f.get("category")} onChange={(e) => f.set({ category: e.target.value })}><option value="">{tx("entries.barcha_turkumlar")}</option>{Object.entries(cats).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
                <select className="ctl" aria-label={tx("common.manba")} value={f.get("origin")} onChange={(e) => f.set({ origin: e.target.value })}><option value="">{tx("entries.barcha_manbalar")}</option>{Object.entries(FIN_ORIGIN).filter(([k]) => !income || k === "manual" || k === "seed").map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></div>
              {d.items.length === 0 ? <Empty title={tx("entries.bu_filtrga_mos_yozuv_yoq")} action={<Button onClick={() => f.set({ status: null, category: null, origin: null, q: null, bolinma: null })}>{tx("common.filtrni_tozalash")}</Button>} /> : <Tbl className="money"><thead><tr><Th k="number" f={f}>{tx("common.yozuv")}</Th><Th k="date" f={f}>{tx("common.sana")}</Th><Th k="category" f={f} first="asc">{tx("common.turkum")}</Th><th>{tx("common.bolinma")}</th><Th k="amount" f={f} className="r">{tx("common.summa_som")}</Th><Th k="status" f={f} first="asc">{tx("common.holat")}</Th></tr></thead>
                <tbody>{d.items.map((e) => <tr key={e.id} data-link className="cursor-pointer" onClick={() => f.set({ yozuv: e.id, page: f.get("page") || null })}><td><button type="button" className="text-left font-medium hover:underline">{e.description}</button><span className="block text-[0.8125rem] text-ink-3">{e.code}, {FIN_ORIGIN[e.origin].toLowerCase()}</span></td><td className="whitespace-nowrap">{date(e.entry_date)}</td><td>{e.category_label}</td><td>{unitNames(e)}</td><td className={cx("r font-medium", e.status === "approved" ? (income ? "text-green-dark" : "") : "text-ink-3")}>{group(e.amount)}</td><td><Badge of={FIN_STATUS} k={e.status} /></td></tr>)}</tbody></Tbl>}
              <Pager d={d} onPage={(p) => f.set({ page: String(p) })} />
            </Panel>
          </div>
          <Panel title={tx("entries.tasdiqlangan_turkumlar")}><p className="num mb-4 text-[1.5rem]">{som(d.counts.approved?.amount ?? "0")}</p>{d.categories.length ? <Bars color={income ? "var(--color-revenue)" : "var(--color-expense)"} rows={d.categories.map((c) => ({ key: c.category, label: c.label, amount: c.amount }))} /> : <p className="text-ink-2">{tx("entries.tasdiqlangan_yozuv_yoq")}</p>}</Panel>
        </div>)}</Query>
      <DemoNote />
      {f.get("yozuv") && !form && <EntryDialog key={f.get("yozuv")} id={f.get("yozuv")} onClose={() => f.set({ yozuv: null, page: f.get("page") || null })} onEdit={setForm} />}
      {form && <EntryForm kind={kind} entry={form === "new" ? undefined : form} onClose={() => setForm(null)} />}
    </>
  );
}
