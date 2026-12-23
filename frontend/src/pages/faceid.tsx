import { tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Check, Minus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { time, when } from "../lib/format";
import { useEmployees } from "../lib/hooks";
import { FACE_OUTCOME } from "../lib/labels";
import type { FaceResult, FaceStatus } from "../lib/types";
import { Badge, Button, cx, Empty, Field, Notice, PageHead, Panel, Query, useAct } from "../ui";
import { useWebcam, WebcamView } from "../ui/webcam";

type S = "ok" | "fail" | "skip" | "wait";
/** Har bosqich alohida: kamera ochilgani yuz tanildi degani emas. */
function stages(cam: boolean, st: FaceStatus | undefined, r: FaceResult | null): [string, S, string][] {
  const o = r?.outcome, face = o === "no_face" || o === "multiple_faces" || o === "too_small", done = !!o?.startsWith("accepted");
  return [
    [tx("common.kamera"), cam ? "ok" : "wait", cam ? tx("faceid.yoqilgan") : tx("faceid.ochiq")],
    [tx("faceid.yuzni_topish"), !r ? "wait" : face ? "fail" : "ok", !r ? tx("faceid.kutilmoqda") : face ? FACE_OUTCOME[o!].text.toLowerCase() : tx("faceid.bitta_yuz")],
    [tx("faceid.tiriklik"), !st?.liveness ? "skip" : !r || face ? "wait" : o === "spoof_suspected" ? "fail" : "ok", !st?.liveness ? tx("faceid.model_ornatilmagan") : r?.liveness != null ? tx("faceid.ball", { 0: r.liveness.toFixed(2) }) : tx("faceid.kutilmoqda")],
    [tx("faceid.tanish"), !r || face || o === "spoof_suspected" ? "wait" : o === "no_match" ? "fail" : "ok", o === "no_match" ? tx("faceid.royxatda_yoq") : done ? r!.employee! : tx("faceid.kutilmoqda")],
    [tx("common.davomat"), done ? (o === "accepted" ? "ok" : "skip") : r ? "fail" : "wait", done ? (o === "accepted" ? tx("faceid.tasdiqlandi") : tx("faceid.menejer_tasdigi_kerak")) : r ? tx("faceid.yozilmadi") : tx("faceid.kutilmoqda")],
  ];
}

export default function FaceId() {
  const { can } = useAuth(), cam = useWebcam(), [res, setRes] = useState<FaceResult | null>(null), [err, setErr] = useState("");
  const st = useQuery({ queryKey: ["face-status"], queryFn: () => api.get<FaceStatus>("/face/status"), staleTime: 60_000 });
  const log = useQuery({ queryKey: ["face-attempts"], queryFn: () => api.get<{ id: string; outcome: string; employee: string | null; is_demo: boolean; liveness: number | null; created_at: string }[]>("/face/attempts") });
  const keys = ["face-attempts", "attendance", "board", "dashboard"];
  const check = useAct(async () => { setErr(""); setRes(null); return api.post<FaceResult>("/face/check", await cam.capture()); }, { keys, done: setRes });
  useEffect(() => { if (check.error) setErr(check.error.message); }, [check.error]);
  useEffect(() => { if (!res && !err) return; const t = setTimeout(() => { setRes(null); setErr(""); }, 12_000); return () => clearTimeout(t); }, [res, err]);
  const demo = st.data?.demo, ok = res?.outcome.startsWith("accepted");
  return (
    <>
      <PageHead title={tx("common.face_id_terminal")} text={tx("faceid.kirishda_va_chiqishda_bir_marta")} />
      <Query q={st} rows={4}>{(s) => (
        <div className="grid items-start gap-4 lg:grid-cols-[1.25fr_1fr]">
          <div className="min-w-0 space-y-4">
            {demo ? <DemoFace onResult={setRes} keys={keys} /> : !s.ready ? <Panel><Empty title={tx("faceid.face_id_hozir_ishlamaydi")} action={can("attendance.manage") && <Link className="link" to="/davomat">{tx("faceid.davomatni_qolda_kiritish")}</Link>}>{s.message}</Empty></Panel> : (
              <>
                <WebcamView cam={cam} />
                <Button v="primary" className="min-h-13 w-full text-[1.0625rem]" disabled={cam.state !== "on"} busy={check.isPending} onClick={() => check.mutate()}>{check.isPending ? tx("faceid.tekshirilmoqda") : tx("faceid.yuzni_tekshirish")}</Button>
                {!s.liveness && <Notice tone="amber">{tx("faceid.tiriklik_modeli_ornatilmagan_surat_bilan")}</Notice>}
              </>
            )}
            <div aria-live="assertive">{(res || err) && <div className={cx("rounded-panel px-5 py-5", ok ? "bg-green-soft" : "bg-orange-soft")}><p className="font-label text-[1.875rem] leading-tight font-bold">{ok ? res?.employee : FACE_OUTCOME[res?.outcome ?? "error"].text}</p><p className="mt-1">{ok && res?.at ? `${res.action === "in" ? tx("common.kirish") : tx("common.chiqish")} ${time(res.at)}. ` : ""}{res?.message ?? err}</p></div>}</div>
          </div>
          <div className="min-w-0 space-y-4">
            {!demo && s.ready && <Panel title={tx("faceid.tekshiruv_bosqichlari")}><ol className="space-y-3">{stages(cam.state === "on", s, res).map(([t, v, d]) => <li key={t} className="flex items-center gap-3"><span className={cx("grid size-6 shrink-0 place-items-center rounded-full", { ok: "bg-green text-midnight", fail: "bg-danger text-white", skip: "bg-amber text-midnight", wait: "bg-raised text-ink-3" }[v])}>{v === "ok" ? <Check size={15} /> : v === "fail" ? <X size={15} /> : <Minus size={15} />}</span><span className="w-28 font-medium">{t}</span><span className="text-ink-2">{d}</span></li>)}</ol><p className="mt-4 text-[0.875rem] text-ink-3">{tx("faceid.tiriklik_passiv_modelda_baholanadi_u")}</p></Panel>}
            <Panel title={tx("faceid.oxirgi_urinishlar")} flush><Query q={log} rows={4}>{(xs) => xs.length === 0 ? <Empty title={tx("faceid.hali_urinish_yoq")} /> : <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">{xs.map((x) => <li key={x.id} className="flex items-center justify-between gap-3 px-4 py-2.5"><span className="min-w-0"><span className="block truncate">{x.employee ?? tx("faceid.nomalum_shaxs")}{x.is_demo && tx("common.demo")}</span><span className="block text-[0.875rem] text-ink-3">{when(x.created_at)}{x.liveness !== null && tx("faceid.tiriklik_2", { 0: x.liveness.toFixed(2) })}</span></span><Badge of={FACE_OUTCOME} k={x.outcome} /></li>)}</ul>}</Query></Panel>
          </div>
        </div>)}
      </Query>
    </>
  );
}

function DemoFace({ onResult, keys }: { onResult: (r: FaceResult) => void; keys: string[] }) {
  const emps = useEmployees(), [id, setId] = useState("");
  const run = useAct((scenario: string) => api.post<FaceResult>("/demo/face", { employee_id: id, scenario }), { keys, done: onResult });
  return (
    <Panel title={tx("faceid.demo_ssenariy")}>
      <p className="mb-4 text-ink-2">{tx("faceid.demo_tashkilotda_kamera_ishlatilmaydi_va")}</p>
      <Field label={tx("common.xodim")} name="employee_id">{(p) => <select {...p} value={id} onChange={(e) => setId(e.target.value)}><option value="">{tx("common.tanlang")}</option>{emps.data?.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}</select>}</Field>
      <div className="mt-4 flex flex-wrap gap-2"><Button v="primary" disabled={!id} busy={run.isPending} onClick={() => run.mutate("success")}>{tx("faceid.muvaffaqiyatli_tanish")}</Button><Button disabled={!id || run.isPending} onClick={() => run.mutate("spoof")}>{tx("faceid.soxta_urinish")}</Button></div>
    </Panel>
  );
}
