import { tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../lib/api";
import { when } from "../lib/format";
import type { AlertPage, SiteAlert } from "../lib/types";
import { cx, useAct } from "./index";
import { ModeTag } from "./vision";

export const useRead = () => useAct((b: { ids?: number[]; all?: boolean }) => api.post("/alerts/read", b), { keys: ["alerts"] });
const DOT: Record<string, string> = { critical: "bg-orange", warning: "bg-amber", info: "bg-blue" };
export function AlertRow({ a, onOpen }: { a: SiteAlert; onOpen: () => void }) {
  return <Link to={a.link} onClick={onOpen} className={cx("flex gap-3 px-4 py-3 hover:bg-raised", !a.read && "bg-blue-soft")}><span className={cx("mt-1.5 size-2 shrink-0 rounded-full", DOT[a.severity])} /><span className="min-w-0 flex-1"><span className={cx("block", !a.read && "font-medium")}>{a.title}{!a.read && <span className="sr-only"> {tx("bell.oqilmagan")}</span>}</span><span className="line-clamp-2 text-[0.8125rem] text-ink-2">{a.body}</span><span className="mt-1 flex items-center gap-2 text-[0.8125rem] text-ink-3">{when(a.created_at)}{a.is_demo && <ModeTag mode="demo" className="!text-[0.75rem]" />}</span></span></Link>;
}

/** Saytdagi bildirishnomalar. Telegram yetkazish holati bilan aralashmaydi: u alohida bo'limda. */
export function BellMenu() {
  const [open, setOpen] = useState(false), box = useRef<HTMLDivElement>(null), read = useRead(), nav = useNavigate();
  const q = useQuery({ queryKey: ["alerts", ""], queryFn: () => api.get<AlertPage>("/alerts"), refetchInterval: 10_000 }), n = q.data?.unread ?? 0;
  useEffect(() => {
    if (!open) return;
    const c = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); }, k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", c); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", c); document.removeEventListener("keydown", k); };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button type="button" aria-label={tx("bell.bildirishnomalar_ta_oqilmagan", { 0: n })} aria-expanded={open} onClick={() => setOpen(!open)} className="relative grid size-10 place-items-center rounded-ctl hover:bg-raised"><Bell size={20} />{n > 0 && <span className="absolute top-0.5 right-0 min-w-[18px] rounded-full bg-danger px-1 text-center text-[0.6875rem] leading-[18px] font-bold text-white">{n > 99 ? "99+" : n}</span>}</button>
      {open && <div role="dialog" aria-label={tx("common.bildirishnomalar")} className="absolute right-0 z-40 mt-2 w-[380px] max-w-[calc(100vw-24px)] overflow-hidden rounded-panel border border-line-2 bg-panel shadow-[0_18px_50px_rgb(0_0_0/0.55)]">
        <div className="flex items-center justify-between border-b border-line px-4 py-2.5"><h2>{tx("common.bildirishnomalar")}</h2>{n > 0 && <button type="button" onClick={() => read.mutate({ all: true })} className="link inline-flex items-center gap-1 text-[0.8125rem]"><Check size={14} />{tx("bell.hammasini_oqildi_deb_belgilash")}</button>}</div>
        <div className="max-h-[60vh] divide-y divide-line overflow-y-auto">{q.data?.items.length ? q.data.items.slice(0, 10).map((a) => <AlertRow key={a.id} a={a} onOpen={() => { if (!a.read) read.mutate({ ids: [a.id] }); setOpen(false); }} />) : <p className="px-4 py-8 text-center text-ink-2">{tx("common.bildirishnoma_yoq")}</p>}</div>
        <button type="button" onClick={() => { setOpen(false); nav("/bildirishnomalar"); }} className="block w-full border-t border-line px-4 py-2.5 text-center text-[0.875rem] text-link hover:bg-raised">{tx("bell.hammasini_korish")}</button>
      </div>}
    </div>
  );
}
