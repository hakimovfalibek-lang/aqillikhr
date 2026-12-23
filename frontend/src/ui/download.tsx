import { Download, Loader2 } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { size } from "../lib/format";
import { tx } from "../lib/i18n";
import { btn, cx, useUI } from "./index";

export const seconds = (v: string | number) => `${Math.floor(Number(v) / 60)}:${String(Math.round(Number(v)) % 60).padStart(2, "0")}`;
/** Fayl haqida: 0:10, 2,4 MB. Noma'lum qiymat yozilmaydi. */
export const about = (f: { size: number | null; duration?: string | number | null }) => [f.duration && seconds(f.duration), f.size != null && size(f.size)].filter(Boolean).join(", ");

/** Yuklab olish: jarayon foizi, tayyor bo'lgach fayl saqlanadi, xato bo'lsa sababi tugma ostida turadi va qayta bosish mumkin. */
export function DownloadButton({ path, label, info, small, className }: { path: string; label?: string; info?: string; small?: boolean; className?: string }) {
  const [pc, setPc] = useState<number | null>(null), [err, setErr] = useState(""), { toast } = useUI(), busy = pc !== null;
  const run = async () => {
    setPc(0); setErr("");
    try { const n = await api.download(path, setPc); toast(tx("download.done", { 0: n })); }
    catch (e) { setErr((e as Error).message); }
    finally { setPc(null); }
  };
  return (
    <span className={cx("inline-flex flex-col items-start", className)}>
      <button type="button" className={btn("secondary", small)} disabled={busy} aria-busy={busy || undefined} onClick={(e) => { e.preventDefault(); void run(); }}>
        {busy ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}{busy ? (pc ? tx("download.progress", { 0: pc }) : tx("download.preparing")) : label ?? tx("download.get")}{!busy && info && <span className="font-normal text-ink-3">{info}</span>}
      </button>
      {err && <span role="alert" className="mt-1 max-w-72 text-[0.8125rem] text-orange-dark">{err}</span>}
    </span>
  );
}
