import { tx } from "../lib/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download, Film, Image as ImageIcon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api, qs } from "../lib/api";
import { useMe } from "../lib/auth";
import { size, todayISO, when } from "../lib/format";
import { useCameras, useFilters } from "../lib/hooks";
import { CATEGORY } from "../lib/labels";
import type { EventCard, Page } from "../lib/types";
import { Button, cx, DateRange, Dialog, Empty, Field, PageHead, Pager, Panel, Query } from "../ui";
import { about, DownloadButton } from "../ui/download";
import { ModeTag, Shot } from "../ui/vision";

type Item = EventCard & { files: { id: string | null; kind: string; size: number | null; duration: string | number | null; mime: string }[] };
export default function ArchivePage() {
  const me = useMe(), [span, setSpan] = useState(false), f = useFilters(), cams = useCameras(), url = "/archive" + qs({ camera_id: f.get("camera_id"), category: f.get("category"), kind: f.get("kind") || "all", date_from: f.get("date_from"), date_to: f.get("date_to"), page: f.get("page") });
  const q = useQuery({ queryKey: ["archive", url], queryFn: () => api.get<Page<Item> & { mp4: boolean }>(url), placeholderData: keepPreviousData });
  return (
    <>
      <PageHead title={tx("common.video_arxiv")} text={tx("archive.faqat_hodisaga_biriktirilgan_rasm_va")}>{!me.org.is_demo && <Button onClick={() => setSpan(true)}><Download size={18} />{tx("archive.span")}</Button>}</PageHead>
      <Panel flush>
        <div className="filters">
          <select className="ctl" aria-label={tx("common.kamera")} value={f.get("camera_id")} onChange={(e) => f.set({ camera_id: e.target.value })}><option value="">{tx("archive.barcha_kameralar")}</option>{cams.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
          <select className="ctl" aria-label={tx("common.turi")} value={f.get("category")} onChange={(e) => f.set({ category: e.target.value })}><option value="">{tx("common.barcha_turlar")}</option>{Object.entries(CATEGORY).filter(([k]) => k !== "camera_error").map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
          <select className="ctl" aria-label={tx("common.fayl")} value={f.get("kind")} onChange={(e) => f.set({ kind: e.target.value })}><option value="">{tx("archive.rasm_va_video")}</option><option value="video">{tx("archive.faqat_video")}</option><option value="image">{tx("archive.faqat_rasm")}</option></select>
          <DateRange from={f.get("date_from")} to={f.get("date_to")} onFrom={(v) => f.set({ date_from: v })} onTo={(v) => f.set({ date_to: v })} />
        </div>
        <Query q={q}>{(d) => d.items.length === 0 ? <Empty title={tx("archive.bu_filtrga_mos_dalil_yoq")}>{tx("archive.saqlash_muddati_otgan_fayllar_ochiriladi")}</Empty> : <>
          <ul className="grid gap-x-3 gap-y-5 p-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">{d.items.map((e) => { const best = e.files.find((x) => x.kind === "video") ?? e.files[0], video = best?.kind === "video"; return (
            <li key={e.id}><Link to={`/hodisalar/${e.id}`} className="group block"><span className="relative block"><Shot e={e} className="w-full rounded-ctl group-hover:brightness-110" /><span className="absolute top-2 left-2">{e.source === "demo" ? <ModeTag mode="demo" /> : <ModeTag mode="live" className="[&>span]:hidden" />}</span><span data-theme="dark" className="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-[4px] bg-midnight/85 px-1.5 py-0.5 text-[0.75rem]">{video ? <Film size={13} /> : <ImageIcon size={13} />}{video ? tx("archive.video") : tx("common.rasm")}</span></span>
              <span className="mt-2 block font-medium group-hover:underline">{e.title}</span><span className="block text-[0.8125rem] text-ink-3">№{e.number}, {e.camera}, {when(e.occurred_at)}</span></Link>{best && <DownloadButton small className="mt-2" path={(best.id ? `/archive/${best.id}/download` : `/archive/events/${e.id}/download`) + (best.mime === "video/webm" && d.mp4 ? "?format=mp4" : "")} info={about(best)} />}</li>); })}</ul>
          <Pager d={d} onPage={(p) => f.set({ page: String(p) })} /></>}</Query>
      </Panel>
      {span && <SpanDialog cams={cams.data ?? []} camera={f.get("camera_id")} onClose={() => setSpan(false)} />}
    </>
  );
}

/** Bitta kameraning vaqt oralig'idagi hamma fayllari, ZIP. Avval nechta va qancha ekani ko'rsatiladi. */
function SpanDialog({ cams, camera, onClose }: { cams: { id: string; name: string }[]; camera: string; onClose: () => void }) {
  const [v, setV] = useState({ camera_id: camera || cams[0]?.id || "", start: `${todayISO()}T00:00`, end: `${todayISO()}T23:59`, kind: "all" });
  const s = qs(v), ok = !!v.camera_id && v.end > v.start, q = useQuery({ queryKey: ["archive-span", s], queryFn: () => api.get<{ files: number; size: number; allowed: boolean; max_files: number }>("/archive/range" + s), enabled: ok, retry: false });
  const on = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  return (
    <Dialog title={tx("archive.span_title")} onClose={onClose}>
      <div className="space-y-4">
        <Field label={tx("common.kamera")} name="camera_id">{(p) => <select {...p} value={v.camera_id} onChange={on("camera_id")}>{cams.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>}</Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label={tx("common.boshlanishi")} name="start">{(p) => <input {...p} type="datetime-local" value={v.start} onChange={on("start")} />}</Field><Field label={tx("common.tugashi")} name="end">{(p) => <input {...p} type="datetime-local" value={v.end} onChange={on("end")} />}</Field></div>
        <Field label={tx("common.fayl")} name="kind">{(p) => <select {...p} value={v.kind} onChange={on("kind")}><option value="all">{tx("archive.rasm_va_video")}</option><option value="video">{tx("archive.faqat_video")}</option><option value="image">{tx("archive.faqat_rasm")}</option></select>}</Field>
        <p aria-live="polite" className={cx("text-[0.9375rem]", q.isError && "text-orange-dark")}>{!ok ? tx("archive.span_order") : q.isError ? q.error.message : !q.data ? tx("index.yuklanmoqda") : q.data.files === 0 ? tx("archive.span_none") : tx("archive.span_found", { 0: q.data.files, 1: size(q.data.size) })}{q.data && q.data.files > 0 && !q.data.allowed && ` ${tx("archive.span_many", { 0: q.data.max_files })}`}</p>
        {ok && q.data?.allowed && <DownloadButton path={"/archive/range/download" + s} label={tx("archive.span_zip")} />}
        <p className="text-[0.8125rem] text-ink-3">{tx("archive.span_hint")}</p>
      </div>
    </Dialog>
  );
}
