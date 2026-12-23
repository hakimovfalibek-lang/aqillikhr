import { tx } from "../lib/i18n";
import { CameraOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "./index";

type State = "off" | "starting" | "on" | "error";
/** Veb-kamera. Kadr faqat tugma bosilganda olinadi va serverga yuboriladi, brauzerda saqlanmaydi. */
export function useWebcam() {
  const ref = useRef<HTMLVideoElement>(null), stream = useRef<MediaStream | null>(null), [state, setState] = useState<State>("off"), [ratio, setRatio] = useState(4 / 3), [error, setError] = useState("");
  const stop = useCallback(() => { stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null; setState("off"); }, []);
  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) { setState("error"); setError(tx("webcam.brauzer_kamerani_faqat_https_yoki")); return; }
    setState("starting");
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" }, audio: false });
      stream.current = s;
      s.getVideoTracks()[0].onended = () => { setState("error"); setError(tx("webcam.kamera_uzildi")); };
      if (ref.current) { ref.current.srcObject = s; await ref.current.play(); setRatio(Math.min(16 / 9, Math.max(3 / 4, ref.current.videoWidth / ref.current.videoHeight || 4 / 3))); }
      setState("on");
    } catch (e) {
      const n = (e as DOMException).name;
      setState("error");
      setError(n === "NotAllowedError" ? tx("webcam.kameraga_ruxsat_berilmagan_manzil_satridagi") : n === "NotFoundError" ? tx("webcam.kamera_topilmadi_qurilma_ulanganini_tekshiring") : n === "NotReadableError" ? tx("webcam.kamera_boshqa_dasturda_band") : tx("webcam.kamerani_ochib_bolmadi"));
    }
  }, []);
  useEffect(() => stop, [stop]);
  const capture = useCallback(async (n = 3): Promise<FormData> => {
    const v = ref.current!, fd = new FormData(), c = document.createElement("canvas");
    c.width = v.videoWidth; c.height = v.videoHeight;
    for (let i = 0; i < n; i++) {
      if (i) await new Promise((r) => setTimeout(r, 350));
      c.getContext("2d")!.drawImage(v, 0, 0);
      fd.append("frames", await new Promise<Blob>((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error(tx("webcam.kadr_olinmadi")))), "image/jpeg", 0.95)), `${i}.jpg`);
    }
    return fd;
  }, []);
  return { ref, state, error, ratio, start, stop, capture };
}
export function WebcamView({ cam }: { cam: ReturnType<typeof useWebcam> }) {
  return (
    <div data-theme="dark" className="relative mx-auto max-h-[72dvh] w-full overflow-hidden rounded-panel bg-midnight text-white" style={{ aspectRatio: cam.ratio, maxWidth: `calc(72dvh * ${cam.ratio})` }}>
      <video ref={cam.ref} muted playsInline className="size-full -scale-x-100 object-cover" />
      {cam.state !== "on" && <div className="absolute inset-0 grid place-items-center p-6 text-center"><div><CameraOff size={30} className="mx-auto mb-3 text-ink-2" /><p className="mx-auto mb-4 max-w-[34ch]">{cam.state === "error" ? cam.error : tx("webcam.kamera_ochiq")}</p><Button v="primary" busy={cam.state === "starting"} onClick={cam.start}>{tx("webcam.kamerani_yoqish")}</Button></div></div>}
      {cam.state === "on" && <div aria-hidden="true" className="absolute top-1/2 left-1/2 aspect-[3/4] h-[58%] -translate-x-1/2 -translate-y-1/2 rounded-[50%] border-2 border-white/70" />}
    </div>
  );
}
