import { tx } from "../lib/i18n";
import { Pencil, Plus, Trash2, Undo2 } from "lucide-react";
import { useRef, useState } from "react";
import { API, api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Camera, CameraZone } from "../lib/types";
import { Badge, Button, cx, Dialog, Empty, Field, Form, Notice, useAct, useRefresh, useUI } from "./index";
import { media } from "./vision";

type P = [number, number];
const OBJ: Record<string, string> = { person: tx("common.odam"), vehicle: tx("common.transport") }, KEYS = ["cameras", "cues", "monitoring", "dashboard", "warehouses"];
const clamp = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 1e4) / 1e4;

/** Zona muharriri. Kadr ustiga bosib nuqta qo'yiladi, nuqtani sudrab yoki klaviatura strelkasi bilan suriladi. */
export function ZoneEditor({ cam, onClose }: { cam: Camera; onClose: () => void }) {
  const { can } = useAuth(), manage = can("cameras.manage"), { toast, ask } = useUI(), refresh = useRefresh(), box = useRef<HTMLDivElement>(null), drag = useRef<number | null>(null);
  const [edit, setEdit] = useState<CameraZone | "new" | null>(cam.zones.length || !manage ? null : "new"), [pts, setPts] = useState<P[]>([]), [zones, setZones] = useState(cam.zones);
  const src = cam.media ? media(cam.media.key, cam.media.duration / 3) : cam.snapshot_at ? `${API}/cameras/${cam.id}/snapshot` : null, z = edit === "new" ? null : edit;
  const at = (e: { clientX: number; clientY: number }): P => { const r = box.current!.getBoundingClientRect(); return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)]; };
  const open = (x: CameraZone | "new" | null) => { setEdit(x); setPts(x && x !== "new" ? x.polygon : []); };
  const del = useAct((x: CameraZone) => api.del(`/cameras/${cam.id}/zones/${x.id}`), { ok: tx("zones.zona_ochirildi"), keys: KEYS, done: (_, x) => { setZones((a) => a.filter((y) => y.id !== x.id)); open(null); } });
  const move = (i: number, p: P) => setPts((a) => a.map((x, n) => (n === i ? p : x)));
  return (
    <Dialog wide title={tx("zones.zonalar", { 0: cam.name })} onClose={onClose}>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(260px,1fr)]">
        <div className="min-w-0">
          <div ref={box} data-theme="dark" data-testid="zone-canvas" className={cx("relative touch-none overflow-hidden rounded-ctl bg-midnight select-none", edit && "cursor-crosshair")} style={{ aspectRatio: cam.vision.width && cam.vision.height ? `${cam.vision.width} / ${cam.vision.height}` : "16 / 9" }}
            onPointerDown={(e) => { if (edit && drag.current === null && e.target === e.currentTarget && pts.length < 16) setPts([...pts, at(e)]); }} onPointerMove={(e) => { if (drag.current !== null) move(drag.current, at(e)); }} onPointerUp={() => { drag.current = null; }}>
            {src ? <img src={src} alt={tx("zones.kamera_kadri")} draggable={false} className="pointer-events-none size-full object-fill" /> : <p className="pointer-events-none absolute inset-0 grid place-items-center px-6 text-center text-ink-2">{tx("zones.kameradan_hali_kadr_kelmagan_zona")}</p>}
            <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" className="pointer-events-none absolute inset-0 size-full">
              {zones.filter((x) => x.id !== z?.id).map((x) => <polygon key={x.id} points={x.polygon.map(([a, b]) => `${a * 1000},${b * 1000}`).join(" ")} fill="var(--color-orange)" fillOpacity={x.is_active ? 0.14 : 0.04} stroke="var(--color-orange)" strokeDasharray="7 5" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />)}
              {pts.length > 1 && <polygon points={pts.map(([a, b]) => `${a * 1000},${b * 1000}`).join(" ")} fill="var(--color-orange)" fillOpacity={pts.length > 2 ? 0.3 : 0} stroke="#fff" strokeWidth="2" vectorEffect="non-scaling-stroke" />}
            </svg>
            {edit && pts.map((p, i) => <button key={i} type="button" aria-label={tx("zones.nuqta_strelkalar_bilan_suriladi_delete", { 0: i + 1 })} style={{ left: `${p[0] * 100}%`, top: `${p[1] * 100}%` }} className="absolute grid size-6 -translate-x-1/2 -translate-y-1/2 cursor-move place-items-center"
              onPointerDown={(e) => { e.stopPropagation(); drag.current = i; e.currentTarget.setPointerCapture(e.pointerId); }} onPointerUp={() => { drag.current = null; }}
              onKeyDown={(e) => { const s = e.shiftKey ? 0.05 : 0.01, d = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key]; if (d) { e.preventDefault(); move(i, [clamp(p[0] + d[0]), clamp(p[1] + d[1])]); } else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); setPts(pts.filter((_, n) => n !== i)); } }}><span className="size-3 rounded-full border-2 border-white bg-danger" /></button>)}
          </div>
          <p className="mt-2 text-[0.875rem] text-ink-3">{edit ? tx("zones.kadrga_bosib_burchaklarni_belgilang_ta", { 0: pts.length }) : tx("zones.zonani_tahrirlash_uchun_royxatdan_tanlang")}</p>
          {edit && pts.length > 0 && <Button small v="ghost" className="mt-1" onClick={() => setPts(pts.slice(0, -1))}><Undo2 size={15} />{tx("zones.oxirgi_nuqtani_olib_tashlash")}</Button>}
        </div>
        <div className="min-w-0">
          {edit ? (
            <Form key={z?.id ?? "new"} submit={tx("zones.zonani_saqlash")} onCancel={() => (zones.length ? open(null) : onClose())} onSubmit={async (v) => {
              if (pts.length < 3) throw new Error(tx("zones.kadrda_kamida_3_ta_nuqta"));
              const objects = ["person", "vehicle"].filter((k) => v[k]);
              if (!objects.length) throw new Error(tx("zones.kimga_taalluqli_ekanini_tanlang_odam"));
              const b = { name: v.name, polygon: pts, objects, direction: v.direction, schedule: v.schedule, severity: v.severity, cooldown_seconds: Number(v.cooldown_seconds), is_active: v.is_active !== "0" };
              const r = await (z ? api.put<CameraZone>(`/cameras/${cam.id}/zones/${z.id}`, b) : api.post<CameraZone>(`/cameras/${cam.id}/zones`, b));
              setZones((a) => (z ? a.map((x) => (x.id === r.id ? r : x)) : [...a, r])); refresh(...KEYS); toast(tx("zones.zona_saqlandi")); open(null);
            }}>
              <Field label={tx("common.zona_nomi")} name="name">{(p) => <input {...p} required maxLength={80} defaultValue={z?.name} placeholder={tx("common.xavfli_hudud")} />}</Field>
              <fieldset><legend className="mb-1 text-[0.875rem] font-medium">{tx("zones.kimga_taalluqli")}</legend><div className="flex gap-4">{(["person", "vehicle"] as const).map((k) => <label key={k} className="flex min-h-10 items-center gap-2"><input type="checkbox" name={k} value="1" className="size-4 accent-blue" defaultChecked={z ? z.objects.includes(k) : k === "person"} />{k === "person" ? tx("common.odam_2") : tx("common.transport_2")}</label>)}</div></fieldset>
              <div className="grid grid-cols-2 gap-3">
                <Field label={tx("zones.qachon")} name="direction">{(p) => <select {...p} defaultValue={z?.direction ?? "enter"}><option value="enter">{tx("zones.kirganda")}</option><option value="exit">{tx("zones.chiqqanda")}</option><option value="both">{tx("zones.ikkalasida")}</option></select>}</Field>
                <Field label={tx("zones.amal_qilishi")} name="schedule">{(p) => <select {...p} defaultValue={z?.schedule ?? "always"}><option value="always">{tx("zones.doim")}</option><option value="after_hours">{tx("zones.ish_vaqtidan_tashqari")}</option></select>}</Field>
                <Field label={tx("common.muhimlik")} name="severity">{(p) => <select {...p} defaultValue={z?.severity ?? "critical"}><option value="critical">{tx("common.kritik")}</option><option value="warning">{tx("common.diqqat")}</option></select>}</Field>
                <Field label={tx("zones.takror_oraligi_s")} name="cooldown_seconds">{(p) => <input {...p} type="number" min={5} max={3600} required defaultValue={z?.cooldown_seconds ?? 30} />}</Field>
              </div>
              {z && <Field label={tx("common.holat")} name="is_active">{(p) => <select {...p} defaultValue={z.is_active ? "1" : "0"}><option value="1">{tx("common.faol")}</option><option value="0">{tx("common.ochirilgan")}</option></select>}</Field>}
            </Form>
          ) : zones.length === 0 ? <Empty title={tx("zones.zona_chizilmagan")} /> : <ul className="divide-y divide-line rounded-ctl border border-line">{zones.map((x) => <li key={x.id} className="flex items-start justify-between gap-3 px-3 py-2.5"><span className="min-w-0"><span className="block font-medium">{x.name}</span><span className="block text-[0.8125rem] text-ink-3">{x.objects.map((o) => OBJ[o]).join(` ${tx("common.and")} `)}, {x.direction === "enter" ? tx("zones.kirganda_2") : x.direction === "exit" ? tx("zones.chiqqanda_2") : tx("zones.kirish_va_chiqishda")}{x.schedule === "after_hours" && tx("zones.ish_vaqtidan_tashqari_2")}</span>{!x.is_active && <Badge>{tx("common.ochirilgan")}</Badge>}</span>
            {manage && <span className="flex shrink-0"><button type="button" aria-label={tx("common.tahrirlash_2", { 0: x.name })} onClick={() => open(x)} className="grid size-9 place-items-center rounded-ctl hover:bg-raised"><Pencil size={16} /></button><button type="button" aria-label={tx("zones.ochirish", { 0: x.name })} onClick={async () => (await ask({ title: tx("zones.zonani_ochirish"), text: tx("zones.boyicha_yangi_hodisa_yaratilmaydi_eski", { 0: x.name }), ok: tx("common.ochirish"), danger: true })) && del.mutate(x)} className="grid size-9 place-items-center rounded-ctl hover:bg-raised"><Trash2 size={16} /></button></span>}</li>)}</ul>}
          {!edit && manage && <Button className="mt-3" onClick={() => open("new")}><Plus size={17} />{tx("zones.yangi_zona")}</Button>}
          {cam.source === "real" && !edit && <div className="mt-4"><Notice tone="gray">{tx("zones.kamera_dasturi_yangi_zonani_10")}</Notice></div>}
        </div>
      </div>
    </Dialog>
  );
}
