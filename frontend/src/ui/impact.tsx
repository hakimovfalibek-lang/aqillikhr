import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { date, group, som, when } from "../lib/format";
import { DOC_TYPE, FIN_STATUS } from "../lib/labels";
import type { EventFull, Impact } from "../lib/types";
import { Badge, Button, cx, Dialog, Field, Form, nul, Panel, Query, useAct, useRefresh, useUI } from "./index";
import { FIN } from "./finance";
import { ModeTag } from "./vision";

/** Hodisaning moliyaviy ta'siri. Uch bosqich aralashmaydi: xavf bahosi, taklif, tasdiqlangan zarar. */
export function ImpactPanel({ e }: { e: EventFull }) {
  const { can } = useAuth(), me = useMe(), on = me.org.is_demo && can("finance.propose"), q = useQuery({ queryKey: ["impact", e.id, e.version], queryFn: () => api.get<Impact>(`/finance/incidents/${e.id}`), enabled: on }), [dlg, setDlg] = useState<"baho" | "taklif" | null>(null), { toast } = useUI(), refresh = useRefresh();
  const use = useAct((b: unknown) => api.put<Impact>(`/finance/incidents/${e.id}/exposure`, b), { ok: tx("impact.ehtimoliy_xavf_baholandi_bu_xarajat"), keys: FIN });
  if (!on || (q.data && !q.data.applicable)) return null;
  return (
    <Panel id="moliya" title={tx("impact.moliyaviy_tasir")} action={<ModeTag mode="demo" />}>
      <Query q={q} rows={3}>{(d) => { const x = d.exposure, p = d.proposals[0], done = p?.status === "approved", s = d.suggestion; const step = (n: string, t: string, ok: boolean, body: React.ReactNode) => <li className="relative pb-5 pl-7 last:pb-0"><span className={cx("absolute top-0.5 left-0 grid size-5 place-items-center rounded-full text-[0.75rem] font-bold", ok ? "bg-green text-midnight" : "bg-raised text-ink-3")}>{n}</span><p className="font-medium">{t}</p>{body}</li>; return (
        <>
          <ol className="before:absolute relative before:top-2 before:bottom-6 before:left-[9.5px] before:w-px before:bg-line">
            {step("1", tx("common.ehtimoliy_xavf"), !!x, x ? <><p className="num mt-1 text-[1.5rem]" data-testid="xavf">{som(x.amount)}</p><p className="text-[0.875rem] text-ink-3">{Number(x.quantity)} × {group(x.unit_value)}, {x.source === "document" ? tx("impact.hujjatdagi_qiymat", { 0: x.document }) : tx("impact.qolda_kiritilgan_qiymat")}{tx("impact.baho_xarajat_emas")}</p>{d.can_estimate && can("events.review") && <Button small v="ghost" className="mt-1 -ml-2" onClick={() => setDlg("baho")}>{tx("impact.bahoni_ozgartirish")}</Button>}</> :
              s ? <><p className="mt-1 text-[0.875rem] text-ink-2">{s.text}</p><p className="mt-1">{rich("impact.baho", { 0: Number(s.quantity) })} {group(s.unit_value)} = <b className="font-medium">{som(s.amount)}</b></p>{d.can_estimate && can("events.review") && <div className="mt-2 flex flex-wrap gap-2"><Button small v="primary" busy={use.isPending} onClick={() => use.mutate({ quantity: s.quantity, line_id: s.line_id, note: s.text })}>{tx("impact.bahoni_qabul_qilish")}</Button><Button small onClick={() => setDlg("baho")}>{tx("common.qolda")}</Button></div>}</> :
                <><p className="mt-1 text-[0.875rem] text-ink-2">{e.recon.status === "matched" ? tx("impact.harakat_hujjat_bilan_mos_baholanadigan") : tx("impact.odam_transport_yoki_zona_signali")}</p>{d.can_estimate && can("events.review") && <Button small className="mt-2" onClick={() => setDlg("baho")}>{tx("impact.xavfni_baholash")}</Button>}</>)}
            {step("2", tx("impact.tuzatish_taklifi"), !!p && p.status !== "rejected", p ? <><p className="mt-1 flex flex-wrap items-center gap-2"><Badge of={FIN_STATUS} k={p.status} /><span className="font-medium">{som(p.amount)}</span></p><p className="mt-1 text-[0.875rem] text-ink-3">{d.can_open_entry ? <Link className="link" to={`/moliya/xarajat?yozuv=${p.id}`}>{p.code}</Link> : p.code}, {p.created_by}, {when(p.created_at)}</p></> : <p className="mt-1 text-[0.875rem] text-ink-3">{d.blocked ?? tx("impact.taklif_yuborishga_tayyor")}</p>)}
            {step("3", tx("impact.moliya_qarori"), done, p?.decided_at ? <p className="mt-1 text-[0.875rem] text-ink-2">{FIN_STATUS[p.status].text}: {p.decided_by}, {date(p.decided_at)}{p.decision_note && `. ${p.decision_note}`}</p> : <p className="mt-1 text-[0.875rem] text-ink-3">{tx("impact.hisobchi_direktor_yoki_ega_tasdiqlagandan")}</p>)}
          </ol>
          {!d.blocked && can("events.review") && <Button v="primary" className="mt-4 w-full" onClick={() => setDlg("taklif")}>{tx("impact.zarar_taklifini_yuborish")}</Button>}
          {dlg === "baho" && <Estimate d={d} e={e} onClose={() => setDlg(null)} />}
          {dlg === "taklif" && x && <Dialog title={tx("impact.zarar_taklifi")} onClose={() => setDlg(null)}><p className="mb-4">{rich("impact.miqdoridagi_taklif_hisobchi_direktor_yoki", { 0: som(x.amount) })}</p><Form submit={tx("impact.taklifni_yuborish")} onCancel={() => setDlg(null)} onSubmit={async (v) => { await api.post(`/finance/incidents/${e.id}/proposal`, v); refresh(...FIN); toast(tx("impact.taklif_yuborildi_tasdiq_kutilmoqda")); setDlg(null); }}><Field label={tx("impact.asos")} name="note" hint={tx("impact.qanday_dalilga_tayanasiz_inventarizatsiya_hujjat")}>{(p) => <textarea {...p} rows={3} required minLength={5} maxLength={500} />}</Field></Form></Dialog>}
        </>); }}</Query>
    </Panel>
  );
}

function Estimate({ d, e, onClose }: { d: Impact; e: EventFull; onClose: () => void }) {
  const [line, setLine] = useState(d.exposure ? "" : d.suggestion?.line_id ?? ""), ln = d.documents.find((x) => x.line_id === line), refresh = useRefresh(), { toast } = useUI();
  return (
    <Dialog title={tx("impact.ehtimoliy_xavfni_baholash")} onClose={onClose}>
      <Form submit={tx("impact.bahoni_saqlash")} onCancel={onClose} onSubmit={async (v) => { await api.put(`/finance/incidents/${e.id}/exposure`, { quantity: v.quantity.replace(",", "."), line_id: nul(line), unit_value: nul((v.unit_value ?? "").replace(/[\s\u00a0]/g, "").replace(",", ".")), note: nul(v.note) }); refresh(...FIN); toast(tx("impact.ehtimoliy_xavf_baholandi_bu_xarajat")); onClose(); }}>
        <Field label={tx("impact.aloqador_hujjat")} name="line_id" hint={d.documents.length ? tx("impact.shu_vaqtga_yaqin_hujjatlar_qiymat") : tx("impact.yaqin_vaqtda_hujjat_topilmadi_miqdor")}>{(p) => <select {...p} value={line} onChange={(x) => setLine(x.target.value)}><option value="">{tx("impact.hujjatsiz_qolda")}</option>{d.documents.map((x) => <option key={x.line_id} value={x.line_id}>{DOC_TYPE[x.doc_type]} №{x.number}, {x.product}, {Number(x.quantity)} {x.unit}</option>)}</select>}</Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={tx("impact.farq_qilgan_miqdor")} name="quantity">{(p) => <input {...p} required inputMode="decimal" defaultValue={d.exposure ? Number(d.exposure.quantity) : d.suggestion ? Number(d.suggestion.quantity) : ""} />}</Field>
          <Field label={tx("impact.birlik_qiymati_som")} name="unit_value">{(p) => ln?.unit_value ? <input {...p} disabled value={group(ln.unit_value)} /> : <input {...p} key={line} required inputMode="decimal" defaultValue={d.exposure && !line ? String(Number(d.exposure.unit_value)) : ""} />}</Field>
        </div>
        <Field label={tx("common.izoh_ixtiyoriy")} name="note">{(p) => <input {...p} maxLength={500} defaultValue={d.exposure?.note ?? ""} />}</Field>
      </Form>
    </Dialog>
  );
}
