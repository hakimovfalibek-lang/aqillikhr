import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Loader2, Maximize, Pause, Play, RotateCcw, VideoOff } from "lucide-react";
import { useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { API, api } from "../lib/api";
import { OBJECT } from "../lib/labels";
import type { Box, CameraZone, Cue, EventCard } from "../lib/types";
import { cx } from "./index";

/** Kuzatuv ranglari: odam binafsha, transport moviy, buzilish qizil, simulyatsiya sariq (index.css bilan bir xil). */
export const isVehicle = (l: string) => l !== "person" && !!OBJECT[l];
const conf = (v: number | null | undefined) => (v == null ? "" : v.toFixed(2).replace(".", ","));
export const media = (key: string, name: string | number) => `${API}/demo/media/${key}/${typeof name === "number" ? `${Math.max(0, Math.floor(name))}.jpg` : name}`;

export interface Sim { track: number | null; label: string; severity: string }

/** Kadr ustidagi belgilar. Faqat berilgan qutilar chiziladi, hech narsa "o'ylab topilmaydi". */
export function Overlay({ boxes, zones = [], hot, sim, small }: { boxes: Box[]; zones?: Pick<CameraZone, "id" | "name" | "polygon">[]; hot?: { tracks: Set<number>; zones: Set<string> }; sim?: Sim | null; small?: boolean }) {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      {zones.length > 0 && <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" className="absolute inset-0 size-full">{zones.map((z) => { const on = hot?.zones.has(z.id); return <polygon key={z.id} points={z.polygon.map(([x, y]) => `${x * 1000},${y * 1000}`).join(" ")} fill="var(--color-orange)" fillOpacity={on ? 0.36 : 0.16} stroke="var(--color-orange)" strokeWidth={on ? 3 : 1.5} strokeDasharray={on ? undefined : "7 5"} vectorEffect="non-scaling-stroke" className="transition-[fill-opacity] duration-200" />; })}</svg>}
      {!small && zones.map((z) => { const top = z.polygon.reduce((a, b) => (b[1] < a[1] ? b : a)); return <span key={z.id} className="absolute max-w-[46%] -translate-x-1/2 truncate rounded-[3px] bg-danger px-1.5 py-px text-[0.75rem] font-medium text-white" style={{ left: `${Math.min(80, Math.max(16, top[0] * 100))}%`, top: `calc(${top[1] * 100}% + 4px)` }}>{rich("vision.taqiqlangan_zona", { 0: z.name })}</span>; })}
      {boxes.map((b, i) => {
        const [x, y, w, h] = b.box, demo = sim && (sim.track === b.track || b.label in SIM_LABEL), bad = !demo && b.track != null && hot?.tracks.has(b.track);
        const tone = demo ? "border-amber" : bad ? "border-orange" : isVehicle(b.label) ? "border-vehicle" : "border-person", chip = demo ? "bg-amber text-midnight" : bad ? "bg-danger text-white" : isVehicle(b.label) ? "bg-vehicle text-midnight" : "bg-person text-midnight";
        return (
          <span key={b.track ?? `i${i}`} className={cx("absolute rounded-[3px]", small ? "border" : "border-2", tone, demo && "border-dashed")} style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }}>
            {!small && <span className={cx("absolute left-[-2px] flex items-center gap-1.5 rounded-[3px] px-1.5 py-px text-[0.75rem] leading-[1.35] font-medium whitespace-nowrap", chip, y > 0.07 ? "bottom-[calc(100%+2px)]" : "top-0")}>
              {demo ? tx("vision.demo", { 0: sim.label }) : <>{OBJECT[b.label] ?? b.label}{b.track != null && ` №${b.track}`}{b.confidence != null && <span className="opacity-75">{conf(b.confidence)}</span>}</>}
            </span>}
          </span>
        );
      })}
    </div>
  );
}
export const SIM_LABEL: Record<string, string> = { ppe_violation: tx("vision.himoya_vositasi_yoq"), fall_detected: tx("vision.xavfli_holat") };

interface Tracks { key: string; fps: number; width: number; height: number; duration: number; model: string; confidence: number; source: string; frames: [number, string, number, number, number, number, number][][] }
export const useTracks = (key?: string | null) => useQuery({ queryKey: ["tracks", key], queryFn: () => api.get<Tracks>(`/demo/media/${key}/tracks.json`), enabled: !!key, staleTime: Infinity });

export interface PlayerHandle { seek: (t: number, play?: boolean) => void; time: () => number }
const clock = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const CUE: Record<string, string> = { zone: "bg-orange", vehicle: "bg-vehicle", person: "bg-person" };

/** Demo video. Qutilar video kadrining o'zidan (mediaTime) olinadi, shuning uchun to'xtatilganda ham, siljitilganda ham mos turadi. */
export function DemoPlayer({ mediaKey, allowed, zones = [], cues = [], sim, start = 0, autoPlay, onCue, onRestart, handle, badge, loop = true, stopAt }: {
  mediaKey: string; allowed?: number[]; zones?: CameraZone[]; cues?: Cue[]; sim?: (Sim & { at: number }) | null; start?: number; autoPlay?: boolean; onCue?: (c: Cue) => void; onRestart?: () => void; handle?: Ref<PlayerHandle>; badge?: ReactNode; loop?: boolean; stopAt?: number;
}) {
  const v = useRef<HTMLVideoElement>(null), box = useRef<HTMLDivElement>(null), tr = useTracks(mediaKey), [t, setT] = useState(start), [on, setOn] = useState(false), [ready, setReady] = useState(false), [bad, setBad] = useState(false), last = useRef(start), cb = useRef(onCue);
  cb.current = onCue;
  const ok = useMemo(() => (allowed ? new Set(allowed) : null), [allowed]);
  const step = useCallback((now: number) => {
    const prev = last.current, el = v.current;
    last.current = now;
    setT(now);
    if (el && !el.paused && now > prev && now - prev < 1) cues.forEach((c) => c.t > prev && c.t <= now && cb.current?.(c));
    if (el && stopAt !== undefined && now >= stopAt && prev < stopAt) el.pause();
  }, [cues, stopAt]);
  useEffect(() => {
    const el = v.current;
    if (!el) return;
    let id = 0, live = true;
    // requestVideoFrameCallback: ekranga chiqqan kadrning aniq vaqti
    if ("requestVideoFrameCallback" in el) {
      const f = (_: number, m: { mediaTime: number }) => { if (!live) return; step(m.mediaTime); id = el.requestVideoFrameCallback(f); };
      id = el.requestVideoFrameCallback(f);
      return () => { live = false; el.cancelVideoFrameCallback(id); };
    }
    const g = () => { if (!live) return; step((el as HTMLVideoElement).currentTime); id = requestAnimationFrame(g); };
    id = requestAnimationFrame(g);
    return () => { live = false; cancelAnimationFrame(id); };
  }, [step]);
  const seek = useCallback((x: number, play?: boolean) => { const el = v.current; if (!el) return; last.current = x; el.currentTime = x; setT(x); if (play) void el.play().catch(() => {}); }, []);
  useImperativeHandle(handle, () => ({ seek, time: () => last.current }), [seek]);
  useEffect(() => { seek(start); }, [mediaKey]); // eslint-disable-line
  const d = tr.data, frame = d ? Math.min(d.frames.length - 1, Math.max(0, Math.round(t * d.fps))) : 0;
  const boxes: Box[] = useMemo(() => (d?.frames[frame] ?? []).filter((b) => !ok || ok.has(b[0])).map(([track, label, confidence, ...b]) => ({ track, label, confidence, box: b as Box["box"] })), [d, frame, ok]);
  const hot = useMemo(() => { const a = cues.filter((c) => c.type === "zone" && t >= c.t && t - c.t < 3.5); return { tracks: new Set(a.map((c) => c.track)), zones: new Set(a.map((c) => c.zone_id!)) }; }, [cues, t]);
  const simOn = sim && t >= sim.at - 1.5 && t <= sim.at + 4 ? sim : null, dur = d?.duration ?? 1;
  return (
    <div ref={box} data-theme="dark" className="group relative flex flex-col overflow-hidden bg-midnight" data-testid="demo-player" data-time={t.toFixed(2)} data-boxes={boxes.length}>
      <div className="relative aspect-video min-h-0 w-full flex-1">
        <video ref={v} src={media(mediaKey, "video.webm")} muted playsInline loop={loop} autoPlay={autoPlay} preload="auto" className="absolute inset-0 size-full object-contain" onPlay={() => setOn(true)} onPause={() => setOn(false)} onLoadedData={() => setReady(true)} onLoadedMetadata={() => seek(start, autoPlay)} onError={() => setBad(true)} />
        {!bad && <Overlay boxes={boxes} zones={zones.filter((z) => z.is_active)} hot={hot} sim={simOn} />}
        {bad ? <p className="absolute inset-0 grid place-items-center px-6 text-center text-ink-2"><span><VideoOff size={28} className="mx-auto mb-2" />{tx("vision.demo_video_ochilmadi_sahifani_yangilang")}</span></p> : !ready && <span className="absolute inset-0 grid place-items-center"><Loader2 size={28} className="animate-spin text-ink-3" /></span>}
        {badge}
      </div>
      <div className="flex items-center gap-1 border-t border-line bg-navy px-2 py-1.5">
        <button type="button" aria-label={on ? tx("common.toxtatish") : tx("vision.ijro_etish")} onClick={() => (v.current?.paused ? void v.current.play() : v.current?.pause())} className="grid size-9 shrink-0 place-items-center rounded-ctl hover:bg-raised">{on ? <Pause size={18} /> : <Play size={18} />}</button>
        <button type="button" aria-label={tx("vision.boshidan")} title={tx("vision.boshidan")} onClick={() => { onRestart?.(); seek(0, true); }} className="grid size-9 shrink-0 place-items-center rounded-ctl hover:bg-raised"><RotateCcw size={16} /></button>
        <div className="relative mx-2 flex h-9 min-w-0 flex-1 items-center">
          <div className="absolute inset-x-0 h-1 rounded bg-raised"><div className="h-full rounded bg-blue" style={{ width: `${(t / dur) * 100}%` }} /></div>
          {cues.map((c) => <span key={c.id} className={cx("absolute h-3 w-[3px] -translate-x-1/2 rounded-sm", CUE[c.type])} style={{ left: `${(c.t / dur) * 100}%` }} />)}
          <input type="range" aria-label={tx("vision.video_vaqti")} min={0} max={dur} step={0.05} value={t} onChange={(e) => seek(Number(e.target.value))} className="absolute inset-0 w-full cursor-pointer opacity-0" />
          <span className="pointer-events-none absolute size-3 -translate-x-1/2 rounded-full bg-white" style={{ left: `${(t / dur) * 100}%` }} />
        </div>
        <span className="shrink-0 text-[0.8125rem] text-ink-3 tabular-nums">{clock(t)} / {clock(dur)}</span>
        <button type="button" aria-label={tx("vision.toliq_ekran")} title={tx("vision.toliq_ekran")} onClick={() => (document.fullscreenElement ? void document.exitFullscreen() : void box.current?.requestFullscreen())} className="grid size-9 shrink-0 place-items-center rounded-ctl hover:bg-raised"><Maximize size={16} /></button>
      </div>
    </div>
  );
}

type LiveState = "connecting" | "live" | "waiting" | "error";
interface LiveMeta { t?: number; boxes?: Box[]; fps?: number | null; width?: number; height?: number; waiting?: boolean }
/** Haqiqiy kamera. Server har kadrni uning qutilari bilan bitta paketda yuboradi: ustki qatlam boshqa kadrga tushib qolmaydi. */
export function LivePlayer({ id, zones, badge }: { id: string; zones: CameraZone[]; badge?: ReactNode }) {
  const cv = useRef<HTMLCanvasElement>(null), box = useRef<HTMLDivElement>(null), [st, setSt] = useState<LiveState>("connecting"), [m, setM] = useState<LiveMeta | null>(null), [paused, setPaused] = useState(false), hold = useRef(false), seen = useRef(0);
  hold.current = paused;
  useEffect(() => {
    const ac = new AbortController();
    let stop = false;
    setSt("connecting"); setM(null); seen.current = 0;
    (async () => {
      while (!stop) {
        try {
          const r = await fetch(`${API}/cameras/${id}/stream`, { signal: ac.signal, credentials: "same-origin" });
          if (!r.ok || !r.body) throw new Error(String(r.status));
          const rd = r.body.getReader();
          let buf = new Uint8Array(0);
          for (;;) {
            const { done, value } = await rd.read();
            if (done) break;
            const n = new Uint8Array(buf.length + value.length);
            n.set(buf); n.set(value, buf.length); buf = n;
            for (;;) {
              if (buf.length < 8) break;
              const dv = new DataView(buf.buffer, buf.byteOffset), j = dv.getUint32(0), k = dv.getUint32(4);
              if (buf.length < 8 + j + k) break;
              const meta = JSON.parse(new TextDecoder().decode(buf.subarray(8, 8 + j))) as LiveMeta, img = buf.slice(8 + j, 8 + j + k);
              buf = buf.slice(8 + j + k);
              if (meta.waiting) { if (Date.now() - seen.current > 5000) setSt("waiting"); continue; }
              if (hold.current) continue;
              const bmp = await createImageBitmap(new Blob([img], { type: "image/jpeg" })), c = cv.current;
              if (!c || stop) return;
              if (c.width !== bmp.width || c.height !== bmp.height) { c.width = bmp.width; c.height = bmp.height; }
              c.getContext("2d")!.drawImage(bmp, 0, 0); bmp.close();
              seen.current = Date.now(); setM(meta); setSt("live");
            }
          }
        } catch { if (!stop) setSt("error"); }
        if (!stop) await new Promise((r) => setTimeout(r, 1500));
      }
    })();
    return () => { stop = true; ac.abort(); };
  }, [id]);
  return (
    <div ref={box} data-theme="dark" className="relative flex flex-col overflow-hidden bg-midnight" data-testid="live-player" data-state={st} data-boxes={m?.boxes?.length ?? 0}>
      <div className="relative aspect-video min-h-0 w-full flex-1">
        <div className="absolute inset-0 m-auto max-h-full max-w-full" style={{ aspectRatio: m?.width && m.height ? `${m.width} / ${m.height}` : "16 / 9" }}>
          <canvas ref={cv} role="img" aria-label={tx("vision.jonli_kamera_kadri")} className={cx("size-full", st !== "live" && "opacity-30")} />
          {st === "live" && <Overlay boxes={m?.boxes ?? []} zones={zones.filter((z) => z.is_active)} />}
        </div>
        {st !== "live" && <p role="status" className="absolute inset-0 grid place-items-center px-6 text-center text-ink-2"><span><Loader2 size={26} className="mx-auto mb-2 animate-spin" />{st === "error" ? tx("vision.oqim_uzildi_qayta_ulanmoqda") : st === "waiting" ? tx("vision.kamera_dasturidan_kadr_kutilmoqda") : tx("vision.kameraga_ulanmoqda")}</span></p>}
        {badge}
      </div>
      <div className="flex items-center gap-2 border-t border-line bg-navy px-2 py-1.5 text-[0.8125rem] text-ink-3">
        <button type="button" aria-label={paused ? tx("vision.davom_ettirish") : tx("vision.kadrni_toxtatish")} onClick={() => setPaused(!paused)} className="grid size-9 place-items-center rounded-ctl text-ink hover:bg-raised">{paused ? <Play size={18} /> : <Pause size={18} />}</button>
        <span className="flex-1">{paused ? tx("vision.toxtatilgan_oxirgi_kadr") : m?.fps ? tx("vision.tahlil_kadr_s", { 0: String(m.fps).replace(".", ",") }) : ""}</span>
        <button type="button" aria-label={tx("vision.toliq_ekran")} onClick={() => (document.fullscreenElement ? void document.exitFullscreen() : void box.current?.requestFullscreen())} className="grid size-9 place-items-center rounded-ctl text-ink hover:bg-raised"><Maximize size={16} /></button>
      </div>
    </div>
  );
}

const MODE: Record<string, [string, string]> = { live: ["LIVE", "bg-danger text-white"], demo: ["DEMO", "bg-demo text-midnight"], offline: ["OFFLINE", "bg-[#475569] text-white"], connecting: ["ULANMOQDA", "bg-action text-white"], not_configured: ["SOZLANMAGAN", "bg-[#475569] text-white"] };
/** Manba belgisi: LIVE faqat server haqiqiy kadr kelayotganini tasdiqlasa. */
export function ModeTag({ mode, className }: { mode: string; className?: string }) {
  const [t, c] = MODE[mode] ?? MODE.offline;
  return <span data-mode={mode} className={cx("inline-flex shrink-0 items-center gap-1.5 rounded-[4px] px-1.5 py-px font-label text-[0.875rem] leading-[1.35] font-bold", c, className)}>{mode === "live" && <span className="size-1.5 animate-pulse rounded-full bg-white" />}{t}</span>;
}
/** Hodisa surati: demo videoning aynan shu soniyasi yoki kameraning shu hodisaga biriktirilgan rasmi. */
export function Shot({ e, className }: { e: { id: string; media: EventCard["media"]; image_id?: string | null; track_id: number | null; category: string }; className?: string }) {
  const src = e.media ? media(e.media.key, e.media.frame) : e.image_id ? `${API}/events/${e.id}/evidence/${e.image_id}` : null, own = e.media?.boxes ?? [];
  return (
    <span data-theme="dark" className={cx("relative block aspect-video shrink-0 overflow-hidden rounded-[4px] bg-midnight", className)}>
      {src ? <img src={src} alt="" loading="lazy" className="size-full object-cover" /> : <VideoOff size={18} className="absolute inset-0 m-auto text-ink-3" />}
      {e.media && own.length > 0 && <Overlay small boxes={own} hot={e.category === "zone_breach" ? { tracks: new Set([e.track_id ?? -1]), zones: new Set() } : undefined} sim={e.category in SIM_LABEL ? { track: e.track_id, label: "", severity: "" } : null} />}
    </span>
  );
}
