import { useState } from "react";
import { api } from "../lib/api";
import { useCameras } from "../lib/hooks";
import { CATEGORY } from "../lib/labels";
import { tx } from "../lib/i18n";
import type { Integrations } from "../lib/types";
import { Dialog, Field, Form, useRefresh, useUI } from "./index";

export type Recipient = Integrations["telegram"]["recipients"][number];
const hm = (t: string | null) => t?.slice(0, 5) ?? "";

export function summary(r: Recipient) {
  return [r.camera_ids === null ? tx("telegram.all_cameras") : tx("telegram.n_cameras", { 0: r.camera_ids.length }), r.categories === null ? tx("telegram.all_kinds") : tx("telegram.n_kinds", { 0: r.categories.length }),
    r.quiet_start && tx("telegram.quiet_short", { 0: `${hm(r.quiet_start)}–${hm(r.quiet_end)}` }), !r.reports && tx("telegram.no_reports")].filter(Boolean).join(", ");
}

function Picks({ legend, all, name, items, value }: { legend: string; all: string; name: string; items: [string, string][]; value: string[] | null }) {
  const [every, setEvery] = useState(value === null);
  return (
    <fieldset>
      <legend className="mb-1.5 text-[0.875rem] font-medium">{legend}</legend>
      <label className="flex min-h-8 items-center gap-2.5"><input type="checkbox" name={`${name}_all`} className="size-4 accent-blue" checked={every} onChange={(e) => setEvery(e.target.checked)} />{all}</label>
      {!every && <div className="mt-1 grid gap-x-4 rounded-ctl border border-line px-3 py-2 sm:grid-cols-2">{items.map(([k, t]) => <label key={k} className="flex min-h-8 items-center gap-2.5"><input type="checkbox" name={`${name}:${k}`} className="size-4 accent-blue" defaultChecked={value?.includes(k)} /><span className="min-w-0 truncate">{t}</span></label>)}</div>}
    </fieldset>
  );
}

/** Kim nimani va qachon oladi. Har kim o'zinikini, boshqaruvchi hammanikini sozlaydi (server ham shunday tekshiradi). */
export function RecipientSettings({ r, kinds, onClose }: { r: Recipient; kinds: string[]; onClose: () => void }) {
  const cams = useCameras(), refresh = useRefresh(), { toast } = useUI(), [quiet, setQuiet] = useState(!!r.quiet_start);
  const pick = (v: Record<string, string>, name: string) => (v[`${name}_all`] ? null : Object.keys(v).filter((k) => k.startsWith(`${name}:`)).map((k) => k.slice(name.length + 1)));
  return (
    <Dialog title={tx("telegram.settings_of", { 0: r.name })} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onSubmit={async (v) => {
        await api.patch(`/integrations/telegram/recipients/${r.id}`, { camera_ids: pick(v, "cam"), categories: pick(v, "kind"), reports: v.reports === "on", quiet_start: quiet ? v.quiet_start : null, quiet_end: quiet ? v.quiet_end : null, ...(quiet ? { quiet_critical: v.quiet_critical === "on" } : {}) });
        refresh("integrations"); toast(tx("common.saqlandi")); onClose();
      }}>
        <Picks legend={tx("common.kameralar")} all={tx("telegram.all_cameras")} name="cam" value={r.camera_ids} items={(cams.data ?? []).map((c) => [c.id, c.name])} />
        <Picks legend={tx("events.hodisa_turi")} all={tx("telegram.all_kinds")} name="kind" value={r.categories} items={kinds.map((k) => [k, CATEGORY[k] ?? k])} />
        <fieldset>
          <legend className="mb-1.5 text-[0.875rem] font-medium">{tx("telegram.quiet")}</legend>
          <label className="flex min-h-8 items-center gap-2.5"><input type="checkbox" className="size-4 accent-blue" checked={quiet} onChange={(e) => setQuiet(e.target.checked)} />{tx("telegram.quiet_on")}</label>
          {quiet && <div className="mt-2 space-y-3 rounded-ctl border border-line p-3">
            <div className="grid grid-cols-2 gap-3"><Field label={tx("common.boshlanishi")} name="quiet_start">{(p) => <input {...p} type="time" required defaultValue={hm(r.quiet_start) || "22:00"} />}</Field><Field label={tx("common.tugashi")} name="quiet_end">{(p) => <input {...p} type="time" required defaultValue={hm(r.quiet_end) || "07:00"} />}</Field></div>
            <label className="flex min-h-8 items-center gap-2.5"><input type="checkbox" name="quiet_critical" className="size-4 accent-blue" defaultChecked={r.quiet_critical} />{tx("telegram.quiet_critical")}</label>
            <p className="text-[0.8125rem] text-ink-3">{tx("telegram.quiet_hint")}</p>
          </div>}
        </fieldset>
        <label className="flex items-start gap-2.5"><input type="checkbox" name="reports" className="mt-1 size-4 accent-blue" defaultChecked={r.reports} /><span>{tx("telegram.reports_on")}<span className="block text-[0.8125rem] text-ink-3">{r.linked ? tx("telegram.reports_hint") : tx("telegram.reports_unlinked")}</span></span></label>
      </Form>
    </Dialog>
  );
}
