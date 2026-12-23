import { rich, tx } from "../lib/i18n";
import { keepPicked, LangSwitch, ThemeToggle } from "../ui/look";
import { useState } from "react";
import frame from "../assets/kirish.jpg";
import { Logo } from "../layout";
import { api, setCsrf } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import type { Box, Me } from "../lib/types";
import { Button, Field, Form } from "../ui";
import { Overlay } from "../ui/vision";

// Demo videoning 34,8-soniyasi va model aynan shu kadrda bergan qutilar (backend/app/demo_media/zal/tracks.json)
const BOXES: Box[] = [{ track: 5, label: "person", confidence: 0.92, box: [0.1371, 0.2978, 0.1347, 0.6006] }, { track: 4, label: "person", confidence: 0.92, box: [0.327, 0.2645, 0.1086, 0.5453] }];
const ZONE = [{ id: "z", name: tx("common.xavfli_hudud"), polygon: [[0.02, 0.3], [0.33, 0.62], [0.24, 0.98], [0, 0.98]] as [number, number][] }], HOT = { tracks: new Set([5]), zones: new Set(["z"]) };
const POINTS = [tx("login.odam_va_transportni_aniqlaydi_taqiqlangan"), tx("login.har_signalni_video_smena_va"), tx("login.yakuniy_qarorni_doim_menejer_chiqaradi")];

export function Login() {
  const { setMe } = useAuth(), [show, setShow] = useState(false);
  return (
    <div className="grid min-h-dvh max-lg:grid-rows-[auto_1fr] lg:grid-cols-[1.5fr_1fr]">
      <div data-theme="dark" className="flex flex-col bg-navy px-6 py-6 text-white lg:px-12 lg:py-9">
        <Logo />
        <div className="hidden flex-1 flex-col justify-center gap-8 lg:flex">
          <p className="max-w-[17ch] font-label text-[clamp(2.75rem,4.2vw,4rem)] leading-[1] font-bold">{tx("login.omborni_kuzatadi_jamoani_boshqaradi")}</p>
          <figure className="max-w-[760px]">
            <div className="relative overflow-hidden rounded-panel border border-line"><img src={frame} alt={tx("login.ombor_zalida_ikki_kishi_biri")} width={1280} height={720} className="block w-full" /><Overlay boxes={BOXES} zones={ZONE} hot={HOT} /></div>
            <figcaption className="mt-2 text-[0.8125rem] text-ink-3">{tx("login.demo_videodan_kadr_qutilar_yolox")}</figcaption>
          </figure>
          <ul className="max-w-[60ch] space-y-1.5 text-ink-2">{POINTS.map((x) => <li key={x} className="flex gap-3"><span className="mt-2.5 h-0.5 w-4 shrink-0 bg-person" />{x}</li>)}</ul>
        </div>
      </div>
      <main className="relative flex items-start justify-center bg-panel px-6 pt-20 pb-10 lg:items-center lg:pt-10">
        <div className="absolute top-5 right-5 flex items-center gap-1"><LangSwitch signed={false} /><ThemeToggle /></div>
        <div className="w-full max-w-[360px]">
          <h1>{tx("login.tizimga_kirish")}</h1>
          <p className="mt-1 mb-6 text-ink-2">{tx("login.tashkilotingiz_bergan_email_va_parolni")}</p>
          <Form full submit={tx("login.submit")} onSubmit={async (v) => { const m = await api.post<Me>("/auth/login", v); setCsrf(m.csrf_token); setMe(await keepPicked(m)); }}>
            <Field label="Email" name="email">{(p) => <input {...p} type="email" autoComplete="username" required autoFocus />}</Field>
            <Field label={tx("common.parol")} name="password">{(p) => <input {...p} type={show ? "text" : "password"} autoComplete="current-password" required />}</Field>
            <label className="flex items-center gap-2 text-[0.875rem]"><input type="checkbox" className="size-4 accent-blue" checked={show} onChange={(e) => setShow(e.target.checked)} />{tx("login.parolni_korsatish")}</label>
          </Form>
          <p className="mt-6 text-[0.875rem] text-ink-3">{tx("login.parolni_unutdingizmi_direktor_yoki_tashkilot")}</p>
        </div>
      </main>
    </div>
  );
}

export function PasswordForm({ done }: { done?: () => void }) {
  const { setMe } = useAuth();
  return (
    <Form submit={tx("login.parolni_saqlash")} onSubmit={async (v, f) => { setMe(await api.post<Me>("/auth/password", v)); f.reset(); done?.(); }}>
      <Field label={tx("login.joriy_parol")} name="current_password">{(p) => <input {...p} type="password" autoComplete="current-password" required />}</Field>
      <Field label={tx("login.yangi_parol")} name="new_password" hint={tx("login.kamida_10_belgi_boshqa_qurilmalardagi")}>{(p) => <input {...p} type="password" autoComplete="new-password" minLength={10} required />}</Field>
    </Form>
  );
}

export function ForcePassword() {
  const me = useMe(), { setMe } = useAuth();
  return (
    <main className="mx-auto max-w-[400px] px-5 pt-[12vh]">
      <h1>{tx("login.yangi_parol_ornating")}</h1>
      <p className="mt-1 mb-6 text-ink-2">{rich("login.siz_vaqtinchalik_parol_bilan_kirdingiz", { 0: me.user.full_name })}</p>
      <PasswordForm />
      <Button v="ghost" className="mt-3" onClick={() => api.post("/auth/logout").finally(() => setMe(null))}>{tx("common.chiqish")}</Button>
    </main>
  );
}
