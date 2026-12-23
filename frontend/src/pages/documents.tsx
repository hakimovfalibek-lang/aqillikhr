import { rich, tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileUp, Plus, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date, dateTime, fromInput, group, toInput } from "../lib/format";
import { useEmployees, useFilters, useSearchBox, useWarehouses } from "../lib/hooks";
import { DOC_SOURCE, DOC_STATUS, DOC_TYPE, EVENT_STATUS } from "../lib/labels";
import type { Doc, ImportResult, Page } from "../lib/types";
import { Badge, Button, DateRange, Dialog, Empty, Facts, Field, Form, Notice, nul, PageHead, Pager, Panel, Query, Tabs, useAct, useRefresh, useUI, Tbl, Th } from "../ui";

export default function Documents() {
  const { can } = useAuth(), f = useFilters(), [add, setAdd] = useState(false), wh = useWarehouses(), tab = f.get("tab") === "import" ? "import" : "docs", manage = can("documents.manage");
  const keys = ["doc_type", "status", "warehouse_id", "date_from", "date_to", "q", "sort", "order", "page"], url = "/documents" + qs(Object.fromEntries(keys.map((k) => [k, f.get(k)])));
  const q = useQuery({ queryKey: ["documents", url], queryFn: () => api.get<Page<Doc>>(url), placeholderData: keepPreviousData, enabled: tab === "docs" }), search = useSearchBox(f.get("q"), (v) => f.set({ q: v }));
  const active = keys.some((k) => !["page", "sort", "order"].includes(k) && f.get(k));
  return (
    <>
      <PageHead title={tx("documents.ombor_hujjatlari")} text={tx("documents.kamera_korgan_harakat_shu_yerdagi")}>{manage && <><Button onClick={() => setAdd(true)}><Plus size={18} />{tx("documents.qolda_kiritish")}</Button><Button v="primary" onClick={() => f.set({ import: "1" })}><FileUp size={18} />{tx("common.1c_faylini_yuklash")}</Button></>}</PageHead>
      <Tabs label={tx("common.hujjatlar")} value={tab} items={[["docs", tx("common.hujjatlar")], ["import", tx("documents.yuklash_tarixi")]]} onChange={(t) => f.set({ tab: t === "import" ? t : null })} />
      {tab === "import" ? <Imports /> : (
        <Panel flush>
          <div className="filters">
            <input {...search} type="search" className="ctl" placeholder={tx("documents.raqam_mahsulot_yoki_masul")} aria-label={tx("common.qidirish")} />
            <select className="ctl" aria-label={tx("common.turi")} value={f.get("doc_type")} onChange={(e) => f.set({ doc_type: e.target.value })}><option value="">{tx("documents.kirim_va_chiqim")}</option>{Object.entries(DOC_TYPE).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
            <select className="ctl" aria-label={tx("common.holat")} value={f.get("status")} onChange={(e) => f.set({ status: e.target.value })}><option value="">{tx("documents.barcha_holatlar")}</option>{Object.entries(DOC_STATUS).map(([k, t]) => <option key={k} value={k}>{t.text}</option>)}</select>
            <select className="ctl" aria-label={tx("common.ombor")} value={f.get("warehouse_id")} onChange={(e) => f.set({ warehouse_id: e.target.value })}><option value="">{tx("common.barcha_omborlar")}</option>{wh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>
            <DateRange from={f.get("date_from")} to={f.get("date_to")} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} />
          </div>
          <Query q={q}>{(d) => d.items.length === 0 ? (active ? <Empty title={tx("documents.mos_hujjat_topilmadi")} /> : <Empty title={tx("common.hujjat_yoq")} action={manage && <Button v="primary" onClick={() => f.set({ import: "1" })}>{tx("common.1c_faylini_yuklash")}</Button>}>{tx("documents.1cdan_kirim_va_chiqim_hisobotini")}</Empty>) : (
            <><Tbl><thead><tr><Th k="number" f={f} first="asc">{tx("common.hujjat")}</Th><Th k="date" f={f}>{tx("common.sana")}</Th><th>{tx("common.ombor")}</th><th>{tx("common.mahsulot")}</th><th className="r">{tx("common.miqdor")}</th><th>{tx("common.masul")}</th><Th k="status" f={f} first="asc">{tx("common.holat")}</Th></tr></thead>
              <tbody>{d.items.map((x) => <tr key={x.id} data-link className="cursor-pointer" onClick={() => f.set({ doc: x.id, page: f.get("page") })}><td><button type="button" className="text-left font-medium hover:underline">{DOC_TYPE[x.doc_type]} №{x.number}</button><span className="block text-[0.875rem] text-ink-3">{DOC_SOURCE[x.source]}</span></td><td className="whitespace-nowrap">{x.has_time ? dateTime(x.doc_date) : date(x.doc_date)}</td><td>{x.warehouse ?? "—"}</td><td>{x.first_product}{x.line_count > 1 && <span className="text-ink-3"> {rich("documents.va_yana_ta", { 0: x.line_count - 1 })}</span>}</td><td className="r">{group(x.total_quantity)}</td><td>{x.responsible ?? "—"}</td><td><Badge of={DOC_STATUS} k={x.status} /></td></tr>)}</tbody></Tbl>
              <Pager d={d} onPage={(p) => f.set({ page: String(p) })} /></>)}</Query>
        </Panel>)}
      {f.get("doc") && <Detail id={f.get("doc")} onClose={() => f.set({ doc: null, page: f.get("page") })} />}
      {f.get("import") && manage && <Import onClose={() => f.set({ import: null })} />}
      {add && <Create onClose={() => setAdd(false)} />}
    </>
  );
}

function Imports() {
  const q = useQuery({ queryKey: ["imports"], queryFn: () => api.get<{ id: string; filename: string; source: string; rows_total: number; created_count: number; skipped_count: number; error_count: number; created_at: string }[]>("/documents/imports") });
  return <Panel flush><Query q={q}>{(xs) => xs.length === 0 ? <Empty title={tx("documents.hali_fayl_yuklanmagan")} /> : <Tbl><thead><tr><th>{tx("common.fayl")}</th><th>{tx("common.vaqti")}</th><th className="r">{tx("documents.qatorlar")}</th><th className="r">{tx("documents.yangi_hujjat")}</th><th className="r">{tx("documents.oldin_bor_edi")}</th><th className="r">{tx("common.xato")}</th></tr></thead><tbody>{xs.map((x) => <tr key={x.id}><td className="break-all">{x.filename}<span className="block text-[0.875rem] text-ink-3">{DOC_SOURCE[x.source]}</span></td><td className="whitespace-nowrap">{dateTime(x.created_at)}</td><td className="r">{x.rows_total}</td><td className="r">{x.created_count}</td><td className="r">{x.skipped_count}</td><td className="r">{x.error_count ? <span className="text-orange-dark">{x.error_count}</span> : 0}</td></tr>)}</tbody></Tbl>}</Query></Panel>;
}

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ["document", id], queryFn: () => api.get<Doc>(`/documents/${id}`) }), { can } = useAuth(), { ask } = useUI();
  const set = useAct((status: string) => api.post(`/documents/${id}/status`, { status }), { ok: tx("documents.hujjat_holati_yangilandi"), keys: ["document", "documents", "dashboard"] });
  return (
    <Dialog wide title={q.data ? `${DOC_TYPE[q.data.doc_type]} №${q.data.number}` : tx("common.hujjat")} onClose={onClose}>
      <Query q={q} rows={5}>{(d) => <>
        <Facts items={[[tx("common.holat"), <Badge of={DOC_STATUS} k={d.status} />], [tx("common.sana"), d.has_time ? dateTime(d.doc_date) : tx("documents.vaqti_korsatilmagan", { 0: date(d.doc_date) })], [tx("common.ombor"), d.warehouse], [tx("common.masul"), d.responsible], [tx("documents.kontragent"), d.counterparty], [tx("common.manba"), DOC_SOURCE[d.source]]]} />
        <div className="mt-4 overflow-x-auto rounded-ctl border border-line"><Tbl><thead><tr><th>{tx("common.kod")}</th><th>{tx("common.mahsulot")}</th><th className="r">{tx("common.miqdor")}</th></tr></thead><tbody>{d.lines?.map((l, i) => <tr key={i}><td>{l.product_code ?? "—"}</td><td>{l.product_name}</td><td className="r">{group(l.quantity)} {l.unit}</td></tr>)}</tbody></Tbl></div>
        {!!d.events?.length && <div className="mt-4"><h3 className="mb-2">{tx("documents.boglangan_hodisalar")}</h3><ul className="space-y-1.5">{d.events.map((e) => <li key={e.id} className="flex items-center gap-2"><Link className="link" to={`/hodisalar/${e.id}`}>№{e.number} {e.title}</Link><Badge of={EVENT_STATUS} k={e.status} /></li>)}</ul></div>}
        {can("documents.manage") && d.source !== "onec" && d.status !== "cancelled" && <div className="mt-5 flex justify-end gap-2"><Button busy={set.isPending} onClick={async () => (await ask({ title: tx("documents.hujjatni_bekor_qilish"), text: tx("documents.bekor_qilingan_hujjat_solishtirishda_qatnashmaydi"), ok: tx("documents.hujjatni_bekor_qilish"), danger: true })) && set.mutate("cancelled")}>{tx("documents.hujjatni_bekor_qilish")}</Button>{d.status === "draft" && <Button v="primary" busy={set.isPending} onClick={() => set.mutate("posted")}>{tx("documents.otkazish")}</Button>}</div>}
        {d.source === "onec" && <p className="mt-4 text-[0.875rem] text-ink-3">{tx("documents.bu_hujjat_holati_faqat_1cda")}</p>}
      </>}</Query>
    </Dialog>
  );
}

function Import({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLInputElement>(null), [file, setFile] = useState<File | null>(null), [st, setSt] = useState("posted"), [r, setR] = useState<ImportResult | null>(null), refresh = useRefresh(), { toast } = useUI();
  const send = useAct((a: { file: File; dry: boolean; st: string }) => { const fd = new FormData(); fd.append("file", a.file); fd.append("dry_run", String(a.dry)); fd.append("default_status", a.st); return api.post<ImportResult>("/documents/import", fd); },
    { done: (x, a) => { setR(x); if (!a.dry) { refresh("documents", "imports", "dashboard"); toast(tx("documents.ta_hujjat_yuklandi", { 0: x.created })); onClose(); } } });
  const check = (f: File | null, s = st) => { setFile(f); setR(null); if (f) send.mutate({ file: f, dry: true, st: s }); };
  return (
    <Dialog wide title={tx("common.1c_faylini_yuklash")} onClose={onClose}>
      <div className="rounded-ctl border border-dashed border-dot bg-surface px-4 py-6 text-center" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); check(e.dataTransfer.files[0] ?? null); }}>
        <input ref={ref} type="file" accept=".csv,.xlsx" className="sr-only" aria-label={tx("documents.fayl_tanlash")} tabIndex={-1} onChange={(e) => { check(e.target.files?.[0] ?? null); e.target.value = ""; }} />
        <p className="font-medium break-all">{file ? file.name : tx("documents.csv_yoki_xlsx_faylni_shu")}</p><Button small className="mt-3" busy={send.isPending && !r} onClick={() => ref.current?.click()}>{file ? tx("documents.boshqa_fayl") : tx("documents.fayl_tanlash")}</Button>
      </div>
      <p className="mt-3 text-[0.875rem] text-ink-2">{tx("documents.ustunlar_hujjat_turi_raqam_sana")}</p>
      <label className="mt-3 block text-[0.875rem] font-medium">{tx("documents.faylda_holat_ustuni_bolmasa")}<select className="ctl mt-1" value={st} onChange={(e) => { setSt(e.target.value); if (file) check(file, e.target.value); }}><option value="posted">{tx("documents.otkazilgan_deb_olinsin")}</option><option value="draft">{tx("documents.qoralama_deb_olinsin")}</option></select></label>
      {send.isError && <div className="mt-4"><Notice tone="orange">{send.error.message}</Notice></div>}
      {r && <div className="mt-4 space-y-3">
        <p><b>{r.rows}</b> {rich("documents.qator_oqildi_ta_yangi_hujjat", { 0: <b>{r.new}</b>, 1: <b>{r.existing}</b>, 2: <b className={r.error_count ? "text-orange-dark" : ""}>{r.error_count}</b> })}</p>
        {r.error_count > 0 && <Notice tone="amber"><p className="font-medium">{tx("documents.xatoli_qatorlar_yuklanmaydi")}</p><ul className="mt-1 max-h-32 overflow-y-auto">{r.errors.map((e, i) => <li key={i}>{rich("documents.qator", { 0: e.row, 1: e.message })}</li>)}</ul></Notice>}
        {r.preview.length > 0 && <div className="max-h-56 overflow-auto rounded-ctl border border-line"><Tbl><thead><tr><th>{tx("common.hujjat")}</th><th>{tx("common.sana")}</th><th>{tx("common.ombor")}</th><th className="r">{tx("common.miqdor")}</th><th /></tr></thead><tbody>{r.preview.map((p, i) => <tr key={i}><td>{DOC_TYPE[p.doc_type]} №{p.number}</td><td >{p.has_time ? dateTime(p.doc_date) : date(p.doc_date)}</td><td>{p.warehouse ?? <span className="text-amber-dark">{tx("common.yoq")}</span>}</td><td className="r">{group(p.quantity)}</td><td>{p.exists && <span className="text-ink-3">{tx("documents.oldin_bor")}</span>}</td></tr>)}</tbody></Tbl></div>}
        <div className="flex justify-end gap-2"><Button onClick={onClose}>{tx("common.bekor_qilish")}</Button><Button v="primary" disabled={r.new === 0} busy={send.isPending} onClick={() => file && send.mutate({ file, dry: false, st })}>{r.new === 0 ? tx("documents.yangi_hujjat_yoq") : tx("documents.ta_hujjatni_yuklash", { 0: r.new })}</Button></div>
      </div>}
    </Dialog>
  );
}

function Create({ onClose }: { onClose: () => void }) {
  const wh = useWarehouses(), emps = useEmployees(), refresh = useRefresh(), { toast } = useUI(), [rows, setRows] = useState([0]);
  return (
    <Dialog wide title={tx("documents.hujjatni_qolda_kiritish")} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (v) => {
        await api.post("/documents", { doc_type: v.doc_type, number: v.number, doc_date: fromInput(v.doc_date), warehouse_id: v.warehouse_id, employee_id: nul(v.employee_id), counterparty: nul(v.counterparty), status: v.status,
          lines: rows.map((i) => ({ product_code: nul(v[`c${i}`]), product_name: v[`n${i}`], quantity: v[`q${i}`], unit: v[`u${i}`] || "quti" })) });
        refresh("documents", "dashboard"); toast(tx("documents.hujjat_saqlandi")); onClose();
      }}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label={tx("common.turi")} name="doc_type">{(p) => <select {...p}><option value="outgoing">{tx("common.chiqim")}</option><option value="incoming">{tx("common.kirim")}</option></select>}</Field>
          <Field label={tx("documents.raqam")} name="number">{(p) => <input {...p} required maxLength={60} />}</Field>
          <Field label={tx("documents.sana_va_vaqt")} name="doc_date">{(p) => <input {...p} type="datetime-local" required defaultValue={toInput(new Date().toISOString())} />}</Field>
          <Field label={tx("common.ombor")} name="warehouse_id">{(p) => <select {...p} required defaultValue=""><option value="" disabled>{tx("common.tanlang")}</option>{wh.data?.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>}</Field>
          <Field label={tx("documents.masul_xodim")} name="employee_id">{(p) => <select {...p}><option value="">{tx("common.belgilanmagan")}</option>{emps.data?.map((w) => <option key={w.id} value={w.id}>{w.full_name}</option>)}</select>}</Field>
          <Field label={tx("common.holat")} name="status">{(p) => <select {...p}><option value="posted">{tx("common.otkazilgan")}</option><option value="draft">{tx("common.qoralama")}</option></select>}</Field>
          <Field label={tx("documents.kontragent")} name="counterparty" className="sm:col-span-3">{(p) => <input {...p} maxLength={200} />}</Field>
        </div>
        <fieldset><legend className="mb-2 font-semibold">{tx("documents.mahsulotlar")}</legend><div className="space-y-2">{rows.map((i) => <div key={i} className="grid grid-cols-[1fr_90px_80px_36px] gap-2 sm:grid-cols-[120px_1fr_100px_90px_36px]"><input className="ctl max-sm:col-span-4" name={`c${i}`} placeholder={tx("common.kod")} aria-label={tx("documents.mahsulot_kodi")} maxLength={80} /><input className="ctl" name={`n${i}`} placeholder={tx("common.nomi")} aria-label={tx("documents.mahsulot_nomi")} required maxLength={200} /><input className="ctl" name={`q${i}`} type="number" min="0.001" step="0.001" placeholder={tx("common.miqdor")} aria-label={tx("common.miqdor")} required /><input className="ctl" name={`u${i}`} defaultValue="quti" aria-label={tx("documents.olchov_birligi")} maxLength={20} /><Button v="ghost" className="!px-0" aria-label={tx("documents.qatorni_ochirish")} disabled={rows.length === 1} onClick={() => setRows(rows.filter((x) => x !== i))}><Trash2 size={17} /></Button></div>)}</div><Button small className="mt-2" onClick={() => setRows([...rows, Math.max(...rows) + 1])}><Plus size={16} />{tx("documents.qator_qoshish")}</Button></fieldset>
      </Form>
    </Dialog>
  );
}
