import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, FileText, Play, Plus, Siren } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, qs } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { dateTime, todayISO, when } from "../lib/format";
import { useFilters, useSearchBox } from "../lib/hooks";
import { REP_DELIVERY, REP_STATUS, REP_TRIGGER } from "../lib/labels";
import type { Page, RepCard, RepPerson, RepRules, RepSchedule, RepSettings, RepSummary } from "../lib/types";
import { Badge, Button, cx, DateRange, Dialog, Empty, Field, Form, Notice, PageHead, Pager, Panel, Query, Tabs, Tbl, useAct, useRefresh, useUI } from "../ui";
import { KIND_ICON, REP, TgMark } from "../ui/report";
import { ModeTag } from "../ui/vision";

export default function AiReportsPage() {
  const { can } = useAuth(), me = useMe(), f = useFilters(), manage = can("reports.manage"), tab = manage && f.get("tab") === "sozlama" ? "sozlama" : "tarix";
  const [make, setMake] = useState(!!f.get("tuzish")), nav = useNavigate(), { toast } = useUI(), refresh = useRefresh(), demo = me.org.is_demo;
  const s = useQuery({ queryKey: ["ai-reports", "summary"], queryFn: () => api.get<RepSummary>("/reports/summary"), refetchInterval: (q) => (q.state.data?.active ? 1_500 : 20_000) });
  const quick = useAct(() => api.post<{ id: string }>("/reports", { kind: "daily", notify: true }), { keys: REP, done: (r) => nav(`/ai-hisobotlar/${r.id}`) });
  const crit = useAct((scenario: string) => api.post<{ id: string | null; suppressed: boolean; code: string | null }>("/reports/demo/critical", { scenario }), { keys: [...REP, "events", "dashboard"], done: (r) => { refresh("ai-reports"); if (r.suppressed) toast(tx("ai_reports.takror_signal_yangi_xabar_yuborilmadi", { 0: r.code ?? tx("ai_reports.oldingi_hisobot") })); if (r.id) nav(`/ai-hisobotlar/${r.id}`); } });
  return (
    <>
      <PageHead title={tx("common.ai_hisobotlar")} text={tx("ai_reports.agent_hisobotni_ozi_tuzadi_va")}>
        {manage && <Button v="primary" onClick={() => setMake(true)}><Plus size={17} />{tx("ai_reports.hisobot_tuzish")}</Button>}
      </PageHead>
      {manage && <Tabs label={tx("common.ai_hisobotlar")} value={tab} onChange={(v) => f.set({ tab: v === "tarix" ? null : v })} items={[["tarix", tx("ai_reports.hisobotlar")], ["sozlama", tx("ai_reports.jadval_va_ruxsatlar")]]} />}
      {tab === "sozlama" ? <SettingsTab demo={demo} /> : (
        <div className="space-y-4">
          {s.data && s.data.failed > 0 && <Notice tone="orange" action={<Button small onClick={() => f.set({ holat: "failed" })}>{tx("common.korish")}</Button>}>{rich("ai_reports.ta_hisobot_tuzilmadi_sababi_hisobot", { 0: s.data.failed })}</Notice>}
          {s.data && !s.data.telegram_linked && <LinkMe />}
          {s.data && <Upcoming s={s.data} />}
          {demo && manage && (
            <Panel title={<span className="flex items-center gap-2"><ModeTag mode="demo" />{tx("ai_reports.agentni_sinab_korish")}</span>}>
              <p className="mb-3 max-w-[75ch] text-ink-2">{tx("ai_reports.hisobot_shu_yerdagi_demo_yozuvlardan")}</p>
              <div className="flex flex-wrap gap-2">
                <Button v="primary" busy={quick.isPending} onClick={() => quick.mutate()}><Play size={16} />{tx("ai_reports.kunlik_hisobotni_hozir_tuzish")}</Button>
                {([["fall", tx("ai_reports.kritik_holat")], ["mismatch", tx("ai_reports.hujjatdan_farq")], ["camera", tx("labels.kamera_uzilishi")]] as const).map(([k, t]) => <Button key={k} busy={crit.isPending && crit.variables === k} disabled={crit.isPending} onClick={() => crit.mutate(k)}><Siren size={16} />{rich("ai_reports.signali", { 0: t })}</Button>)}
              </div>
            </Panel>
          )}
          <History kinds={s.data?.kinds ?? []} live={!!s.data?.active} />
        </div>
      )}
      {make && <MakeDialog kinds={(s.data?.kinds ?? []).filter((k) => k.key !== "critical")} demo={demo} onClose={() => setMake(false)} />}
    </>
  );
}

function LinkMe() {
  const [code, setCode] = useState<{ command: string; bot_username: string | null } | null>(null);
  const link = useAct(() => api.post<{ command: string; bot_username: string | null }>("/reports/telegram/link-code"), { done: setCode });
  return <>
    <Notice action={<Button small busy={link.isPending} onClick={() => link.mutate()}>{tx("common.telegramni_ulash")}</Button>}>{tx("ai_reports.hisobotlar_hozircha_sizga_faqat_saytda")}</Notice>
    {code && <Dialog title={tx("common.telegramni_ulash")} onClose={() => setCode(null)}><p>{rich("ai_reports.shu_buyruqni_yuboring_kod_15", { 0: code.bot_username ? <a className="link" href={`https://t.me/${code.bot_username}`} target="_blank" rel="noreferrer">@{code.bot_username}</a> : tx("ai_reports.tashkilot_botiga") })}</p><p className="mt-3 rounded-ctl bg-raised px-4 py-3 font-medium select-all">{code.command}</p></Dialog>}
  </>;
}

function Upcoming({ s }: { s: RepSummary }) {
  const last = ["daily", "weekly", "monthly"].filter((k) => s.latest[k] || s.next.some((n) => n.kind === k));
  if (!last.length) return null;
  return (
    <div className="grid gap-px overflow-hidden rounded-panel border border-line bg-line md:grid-cols-3">
      {last.map((k) => { const r = s.latest[k], n = s.next.find((x) => x.kind === k), I = KIND_ICON[k]; return (
        <section key={k} className="flex min-w-0 flex-col bg-panel p-4">
          <h2 className="flex items-center gap-2"><I size={18} className="shrink-0 text-ink-3" />{r?.kind_label ?? n?.kind_label}</h2>
          {r ? <><Link to={`/ai-hisobotlar/${r.id}`} className="mt-2 block text-ink-2 hover:text-ink">{r.headline ?? tx("ai_reports.hisobot_tayyor")}</Link><p className="mt-2 text-[0.8125rem] text-ink-3">{r.title.split(": ").slice(1).join(": ")}</p></> : <p className="mt-2 text-ink-3">{tx("ai_reports.hali_tuzilmagan")}</p>}
          <p className="mt-auto pt-3 text-[0.875rem] text-ink-2">{n ? <>{tx("ai_reports.keyingisi")} <b className="font-medium text-ink">{when(n.next_run_at)}</b></> : tx("ai_reports.avtomatik_jadval_ochirilgan")}</p>
        </section>); })}
    </div>
  );
}

function History({ kinds, live }: { kinds: { key: string; label: string }[]; live: boolean }) {
  const f = useFilters(), search = useSearchBox(f.get("q"), (v) => f.set({ q: v || null })), kind = f.get("tur");
  const p = { kind: kind ? [kind] : [], status: f.get("holat"), delivery: f.get("yetkazish"), q: f.get("q"), date_from: f.get("dan"), date_to: f.get("gacha"), page: f.get("page") || 1 };
  const q = useQuery({ queryKey: ["ai-reports", "list", p], queryFn: () => api.get<Page<RepCard>>("/reports" + qs(p)), refetchInterval: live ? 1_500 : 20_000 });
  const on = !!(kind || p.status || p.delivery || p.q || p.date_from || p.date_to);
  return (
    <Panel title={tx("common.tarix")} flush>
      <div className="flex flex-wrap gap-1 border-b border-line px-3 py-2" role="group" aria-label={tx("ai_reports.hisobot_turi")}>
        {[{ key: "", label: tx("common.barchasi") }, ...kinds].map((k) => <button key={k.key} type="button" aria-pressed={kind === k.key} onClick={() => f.set({ tur: k.key || null })} className={cx("min-h-9 rounded-ctl px-3 text-[0.9375rem]", kind === k.key ? "bg-raised font-medium text-ink" : "text-ink-2 hover:text-ink")}>{k.label}</button>)}
      </div>
      <div className="filters items-center [&>.ranges]:!basis-[420px]">
        <input {...search} type="search" className="ctl" placeholder={tx("ai_reports.raqami_yoki_hodisa_nomi")} aria-label={tx("common.qidirish")} />
        <DateRange from={p.date_from} to={p.date_to} onFrom={(v) => f.set({ dan: v || null })} onTo={(v) => f.set({ gacha: v || null })} />
        <select className="ctl" aria-label={tx("ai_reports.hisobot_holati")} value={p.status} onChange={(e) => f.set({ holat: e.target.value || null })}><option value="">{tx("ai_reports.har_qanday_holat")}</option>{Object.entries(REP_STATUS).filter(([k]) => k !== "generated").map(([k, v]) => <option key={k} value={k}>{v.text}</option>)}</select>
        <select className="ctl" aria-label={tx("ai_reports.yetkazish_holati")} value={p.delivery} onChange={(e) => f.set({ yetkazish: e.target.value || null })}><option value="">{tx("ai_reports.har_qanday_yetkazish")}</option>{["delivered", "queued", "failed", "simulated", "not_linked"].map((k) => <option key={k} value={k}>{REP_DELIVERY[k].text}</option>)}</select>
        {on && <Button v="ghost" onClick={() => f.set({ tur: null, holat: null, yetkazish: null, q: null, dan: null, gacha: null })}>{tx("ai_reports.tozalash")}</Button>}
      </div>
      <Query q={q}>{(d) => d.items.length === 0 ? <Empty title={on ? tx("ai_reports.bu_filtr_boyicha_hisobot_yoq") : tx("ai_reports.hali_hisobot_tuzilmagan")}>{on ? tx("ai_reports.filtrlarni_ozgartirib_koring") : tx("ai_reports.birinchi_hisobot_jadval_vaqti_kelganda")}</Empty> : <>
        <Tbl><thead><tr><th>{tx("common.hisobot")}</th><th>{tx("common.tuzilgan")}</th><th>{tx("common.holat")}</th><th>Telegram</th><th>{tx("ai_reports.fayllar")}</th></tr></thead><tbody>{d.items.map((r) => { const I = KIND_ICON[r.kind], ok = r.status === "validated" && r.headline !== null; return (
          <tr key={r.id} data-link>
            <td className="!whitespace-normal max-md:col-span-2"><Link to={`/ai-hisobotlar/${r.id}`} className="flex gap-3"><I size={18} className={cx("mt-0.5 shrink-0", r.kind === "critical" ? "text-orange-dark" : "text-ink-3")} /><span className="min-w-0"><span className="font-medium hover:underline">{r.title}</span>{r.is_demo && <ModeTag mode="demo" className="ml-2" />}<span className="mt-0.5 line-clamp-2 block max-w-[70ch] text-[0.875rem] text-ink-2">{r.headline ?? r.last_error ?? tx("common.tuzilmoqda")}</span><span className="block text-[0.8125rem] text-ink-3">{r.code}, {REP_TRIGGER[r.trigger].toLowerCase()}{r.version > 1 && tx("ai_reports.nusxa", { 0: r.version })}{r.suppressed > 0 && tx("ai_reports.yana_ta_takror_signal", { 0: r.suppressed })}</span></span></Link></td>
            <td className="whitespace-nowrap">{r.generated_at ? when(r.generated_at) : "—"}</td>
            <td><Badge of={REP_STATUS} k={r.status} /></td>
            <td><TgMark c={r.channels} /></td>
            <td>{ok ? <span className="-ml-2 inline-flex"><FileButton r={r} ext="pdf" /><FileButton r={r} ext="xlsx" /></span> : "—"}</td>
          </tr>); })}</tbody></Tbl>
        <Pager d={d} onPage={(n) => f.set({ page: String(n) })} />
      </>}</Query>
    </Panel>
  );
}
function FileButton({ r, ext }: { r: RepCard; ext: "pdf" | "xlsx" }) {
  const a = useAct(() => api.download(`/reports/${r.id}/${ext}`)), t = ext === "pdf" ? "PDF" : "Excel", bad = !!r.channels[ext]?.failed;
  return <Button small v="ghost" className="!gap-1.5 !px-2" busy={a.isPending} aria-label={tx("ai_reports.yuklash", { 0: r.code, 1: t })} onClick={() => a.mutate()}>{!a.isPending && (ext === "pdf" ? <FileText size={16} /> : <FileSpreadsheet size={16} />)}<span className={bad ? "text-orange-dark" : ""}>{t}</span></Button>;
}

function MakeDialog({ kinds, demo, onClose }: { kinds: { key: string; label: string }[]; demo: boolean; onClose: () => void }) {
  const [k, setK] = useState("daily"), nav = useNavigate(), refresh = useRefresh(), t = todayISO(), range = !["daily", "weekly", "monthly"].includes(k), [a, setA] = useState(todayISO(-29)), [b, setB] = useState(t);
  return (
    <Dialog title={tx("ai_reports.hisobot_tuzish")} onClose={onClose}>
      <Form submit={tx("ai_reports.tuzish")} onCancel={onClose} onSubmit={async (v) => {
        const body = { kind: k, notify: v.notify === "on", ...(range ? { date_from: a, date_to: b } : k === "monthly" ? { date_to: `${v.month}-01` } : { date_to: v.day }) };
        const r = await api.post<{ id: string }>("/reports", body);
        refresh(...REP); nav(`/ai-hisobotlar/${r.id}`);
      }}>
        <Field label={tx("common.turi")} name="kind">{(p) => <select {...p} value={k} onChange={(e) => setK(e.target.value)}>{kinds.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select>}</Field>
        {k === "daily" && <Field label={tx("common.kun")} name="day" hint={tx("ai_reports.bugun_tanlansa_hozirgi_daqiqagacha_hisoblanadi")}>{(p) => <input {...p} type="date" required max={t} defaultValue={t} />}</Field>}
        {k === "weekly" && <Field label={tx("ai_reports.hafta_oxiri")} name="day" hint={tx("ai_reports.shu_kun_bilan_tugaydigan_yetti")}>{(p) => <input {...p} type="date" required max={t} defaultValue={todayISO(-1)} />}</Field>}
        {k === "monthly" && <Field label={tx("common.oy")} name="month">{(p) => <input {...p} type="month" required max={t.slice(0, 7)} defaultValue={new Date(Date.UTC(Number(t.slice(0, 4)), Number(t.slice(5, 7)) - 2, 1)).toISOString().slice(0, 7)} />}</Field>}
        {range && <Field label={tx("common.davr")} name="date_from">{() => <DateRange from={a} to={b} onFrom={setA} onTo={setB} />}</Field>}
        <label className="flex items-start gap-2.5"><input type="checkbox" name="notify" className="mt-1 size-4" /><span>{tx("ai_reports.telegramga_ham_yuborilsin")}<span className="block text-[0.8125rem] text-ink-3">{demo ? tx("ai_reports.demoda_xabar_yuborilmaydi_holati_demo") : tx("ai_reports.har_kim_faqat_oz_roliga")}</span></span></label>
      </Form>
    </Dialog>
  );
}

// ---------- Sozlamalar ----------
function SettingsTab({ demo }: { demo: boolean }) {
  const q = useQuery({ queryKey: ["ai-reports", "settings"], queryFn: () => api.get<RepSettings>("/reports/settings") });
  return <Query q={q} rows={10}>{(d) => (
    <div className="space-y-4">
      {!d.worker && <Notice tone="orange">{tx("ai_reports.serverda_hisobot_ishchisi_ochirilgan_report")}</Notice>}
      <Panel title={tx("ai_reports.avtomatik_jadval")} flush><div className="grid divide-line max-lg:divide-y lg:grid-cols-3 lg:divide-x">{d.schedules.map((s) => <ScheduleForm key={s.kind + s.next_run_at} s={s} demo={demo} />)}</div></Panel>
      <div className="grid items-start gap-4 xl:grid-cols-[1fr_1fr]"><RulesPanel r={d.rules} /><AiPanel d={d} demo={demo} /></div>
      <People d={d} />
    </div>)}</Query>;
}
const p2 = (n: number) => String(n).padStart(2, "0");
const Check = ({ name, on, children, hint }: { name: string; on: boolean; children: React.ReactNode; hint?: string }) => <label className="flex items-start gap-2.5"><input type="checkbox" name={name} defaultChecked={on} className="mt-1 size-4" /><span>{children}{hint && <span className="block text-[0.8125rem] text-ink-3">{hint}</span>}</span></label>;

function ScheduleForm({ s, demo }: { s: RepSchedule; demo: boolean }) {
  const refresh = useRefresh(), { toast } = useUI(), I = KIND_ICON[s.kind];
  return (
    <div className="p-4">
      <h3 className="mb-3 flex items-center gap-2 text-[1rem]"><I size={18} className="text-ink-3" />{s.kind_label}</h3>
      <Form submit={tx("common.saqlash")} onSubmit={async (v) => {
        const [hour, minute] = v.time.split(":").map(Number);
        const r = await api.put<{ next_run_at: string }>("/reports/schedules", { kind: s.kind, enabled: v.enabled === "on", hour, minute, weekday: Number(v.weekday ?? 1), month_day: Number(v.month_day ?? 1), telegram: v.telegram === "on", attach_pdf: v.attach_pdf === "on", attach_xlsx: v.attach_xlsx === "on" });
        refresh(...REP); toast(v.enabled === "on" ? tx("ai_reports.saqlandi_keyingisi", { 0: dateTime(r.next_run_at) }) : tx("ai_reports.avtomatik_hisobot_ochirildi"));
      }}>
        <Check name="enabled" on={s.enabled}>{tx("ai_reports.avtomatik_tuzilsin")}</Check>
        <div className="grid grid-cols-2 gap-3">
          <Field label={tx("ai_reports.soat_toshkent")} name="time">{(p) => <input {...p} type="time" required defaultValue={`${p2(s.hour)}:${p2(s.minute)}`} />}</Field>
          {s.kind === "weekly" && <Field label={tx("ai_reports.hafta_kuni")} name="weekday">{(p) => <select {...p} defaultValue={s.weekday}>{[tx("ai_reports.dushanba"), tx("ai_reports.seshanba"), tx("ai_reports.chorshanba"), tx("ai_reports.payshanba"), tx("ai_reports.juma"), tx("ai_reports.shanba"), tx("ai_reports.yakshanba")].map((t, i) => <option key={t} value={i + 1}>{t}</option>)}</select>}</Field>}
          {s.kind === "monthly" && <Field label={tx("ai_reports.oy_kuni")} name="month_day">{(p) => <select {...p} defaultValue={s.month_day}>{Array.from({ length: 28 }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}</select>}</Field>}
        </div>
        <p className="text-[0.8125rem] text-ink-3">{s.kind === "daily" ? tx("ai_reports.shu_soatgacha_bolgan_kun_tushdan") : s.kind === "weekly" ? tx("ai_reports.oxirgi_yetti_toliq_kun_undan") : tx("ai_reports.otgan_toliq_oy_undan_oldingi")}</p>
        <Check name="telegram" on={s.telegram} hint={demo ? tx("ai_reports.demoda_yuborilmaydi") : undefined}>{tx("ai_reports.telegramga_yuborilsin")}</Check>
        <Check name="attach_pdf" on={s.attach_pdf}>{tx("ai_reports.pdf_ilova_qilinsin")}</Check>
        <Check name="attach_xlsx" on={s.attach_xlsx} hint={tx("ai_reports.attach_xlsx_hint")}>{tx("ai_reports.attach_xlsx")}</Check>
        {s.enabled && <p className="text-[0.875rem] text-ink-2">{rich("ai_reports.keyingisi_2", { 0: dateTime(s.next_run_at) })}</p>}
      </Form>
    </div>
  );
}
function RulesPanel({ r }: { r: RepRules }) {
  const refresh = useRefresh(), { toast } = useUI();
  return (
    <Panel title={tx("ai_reports.kritik_ogohlantirish_qoidalari")}>
      <Form submit={tx("common.saqlash")} onSubmit={async (v) => { await api.put("/reports/rules", { alert_zone: v.alert_zone === "on", alert_critical: v.alert_critical === "on", alert_camera: v.alert_camera === "on", alert_safety_count: Number(v.alert_safety_count), alert_discrepancy_qty: Number(v.alert_discrepancy_qty), alert_cooldown_minutes: Number(v.alert_cooldown_minutes), ai_external: r.ai_external }); refresh(...REP); toast(tx("ai_reports.qoidalar_saqlandi")); }}>
        <Check name="alert_zone" on={r.alert_zone}>{tx("ai_reports.taqiqlangan_zona_buzilganda")}</Check>
        <Check name="alert_critical" on={r.alert_critical}>{tx("ai_reports.yuqori_ustuvorlikdagi_har_qanday_hodisada")}</Check>
        <Check name="alert_camera" on={r.alert_camera}>{tx("ai_reports.kamera_bilan_aloqa_uzilganda")}</Check>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label={tx("ai_reports.takrorlangan_xavfsizlik")} name="alert_safety_count" hint={tx("ai_reports.bir_soatda_shuncha_marta_0")}>{(p) => <input {...p} type="number" min={0} max={50} required defaultValue={r.alert_safety_count} />}</Field>
          <Field label={tx("ai_reports.hujjatdan_farq")} name="alert_discrepancy_qty" hint={tx("ai_reports.shuncha_birlikdan_boshlab_0_bolsa")}>{(p) => <input {...p} type="number" min={0} required defaultValue={r.alert_discrepancy_qty} />}</Field>
          <Field label={tx("ai_reports.takror_oraligi_daqiqa")} name="alert_cooldown_minutes" hint={tx("ai_reports.bir_kamera_va_sabab_uchun")}>{(p) => <input {...p} type="number" min={1} max={1440} required defaultValue={r.alert_cooldown_minutes} />}</Field>
        </div>
      </Form>
    </Panel>
  );
}
function AiPanel({ d, demo }: { d: RepSettings; demo: boolean }) {
  const { ask } = useUI(), set = useAct((on: boolean) => api.put("/reports/rules", { ...d.rules, ai_external: on }), { ok: tx("common.saqlandi"), keys: REP });
  return (
    <Panel title={tx("ai_reports.izohni_kim_yozadi")} action={<Badge tone={d.ai.configured && d.ai.enabled ? "green" : "gray"}>{d.ai.configured && d.ai.enabled ? tx("ai_reports.ai_modeli") : tx("ai_reports.server_qoidalari")}</Badge>}>
      <div className="space-y-3 text-ink-2">
        <p>{tx("ai_reports.raqamlarni_har_doim_server_hisoblaydi")}</p>
        {!d.ai.configured ? <Notice tone="gray">{rich("ai_reports.ai_modeli_ulanmagan_hozir_hamma", { 0: demo ? tx("ai_reports.demo_belgisi_bilan") : "" })}</Notice> : <>
          <p>{rich("ai_reports.model_unga_faqat_yigma_korsatkichlar", { 0: <b className="font-medium text-ink">{d.ai.model}</b> })}</p>
          <Button busy={set.isPending} v={d.ai.enabled ? "secondary" : "primary"} onClick={async () => (d.ai.enabled || (await ask({ title: tx("ai_reports.ai_modelidan_foydalanish"), text: tx("ai_reports.hisobotdagi_yigma_raqamlar_jumladan_demo"), ok: tx("ai_reports.roziman") }))) && set.mutate(!d.ai.enabled)}>{d.ai.enabled ? tx("ai_reports.ai_modelini_ochirish") : tx("ai_reports.ai_modelini_yoqish")}</Button></>}
      </div>
    </Panel>
  );
}
function People({ d }: { d: RepSettings }) {
  const { can } = useAuth(), [edit, setEdit] = useState<RepPerson | null>(null), name = (id: string) => d.units.find((u) => u.id === id)?.name ?? tx("ai_reports.nofaol_bolinma");
  return (
    <Panel title={tx("ai_reports.kim_nimani_oladi")} flush>
      <Tbl><thead><tr><th>{tx("common.xodim")}</th><th>{tx("ai_reports.hisobot_tarkibi")}</th><th>{tx("common.bolinmalar")}</th><th>Telegram</th><th className="r" /></tr></thead><tbody>{d.people.map((p) => (
        <tr key={p.user_id}><td><span className="font-medium">{p.name}</span><span className="block text-[0.875rem] text-ink-3">{p.role_label}</span></td>
          <td className="!whitespace-normal max-md:col-span-2">{p.receives ? <>{p.groups.join(", ")}{p.kinds && <span className="block text-[0.875rem] text-ink-3">{tx("ai_reports.telegramga_faqat")} {p.kinds.map((k) => d.kinds.find((x) => x.key === k)?.label.toLowerCase()).join(", ") || tx("ai_reports.hech_biri")}</span>}</> : <span className="text-ink-3">{tx("ai_reports.hisobot_olmaydi")}</span>}</td>
          <td className="!whitespace-normal">{!p.receives ? "—" : p.units.length ? p.units.map(name).join(", ") : tx("common.butun_tashkilot")}</td>
          <td><Badge tone={p.telegram === "linked" ? "green" : "gray"}>{p.telegram === "linked" ? tx("common.ulangan") : p.telegram === "demo" ? "Demo" : tx("common.ulanmagan")}</Badge></td>
          <td className="r">{can("users.manage") && <Button small onClick={() => setEdit(p)}>{tx("common.ozgartirish")}</Button>}</td></tr>))}</tbody></Tbl>
      <p className="border-t border-line px-4 py-3 text-[0.875rem] text-ink-3">{tx("ai_reports.tarkib_rolga_bogliq_menejer_moliya")}</p>
      {edit && <PersonDialog d={d} p={edit} onClose={() => setEdit(null)} />}
    </Panel>
  );
}
function PersonDialog({ d, p, onClose }: { d: RepSettings; p: RepPerson; onClose: () => void }) {
  const refresh = useRefresh(), { toast } = useUI(), kinds = d.kinds.filter((k) => p.available_kinds.includes(k.key));
  return (
    <Dialog title={`${p.name}, ${p.role_label.toLowerCase()}`} onClose={onClose}>
      <Form submit={tx("common.saqlash")} onCancel={onClose} onSubmit={async (_, form) => {
        const f = new FormData(form), ks = f.getAll("kinds") as string[], ok = f.get("receives") === "on";
        await api.put(`/reports/people/${p.user_id}`, { units: f.getAll("units"), access: ok ? (p.role === "viewer" ? true : null) : p.role === "viewer" ? null : false, kinds: ks.length === kinds.length ? null : ks });
        refresh(...REP); toast(tx("common.saqlandi")); onClose();
      }}>
        <Check name="receives" on={p.receives} hint={p.role === "viewer" ? tx("ai_reports.kuzatuvchi_standart_boyicha_hisobot_olmaydi") : undefined}>{tx("ai_reports.hisobotlarni_kora_oladi")}</Check>
        <fieldset><legend className="mb-2 text-[0.875rem] font-medium">{tx("ai_reports.telegramga_keladigan_turlar")}</legend><div className="grid grid-cols-2 gap-2">{kinds.map((k) => <label key={k.key} className="flex items-center gap-2"><input type="checkbox" name="kinds" value={k.key} defaultChecked={p.kinds === null || p.kinds.includes(k.key)} className="size-4" />{k.label}</label>)}</div></fieldset>
        {p.scopable && d.units.length > 0 && <fieldset><legend className="mb-1 text-[0.875rem] font-medium">{tx("ai_reports.biriktirilgan_bolinmalar")}</legend><p className="mb-2 text-[0.8125rem] text-ink-3">{tx("ai_reports.hech_biri_tanlanmasa_butun_tashkilot")}</p><div className="grid gap-2 sm:grid-cols-2">{d.units.map((u) => <label key={u.id} className="flex items-center gap-2"><input type="checkbox" name="units" value={u.id} defaultChecked={p.units.includes(u.id)} className="size-4" />{u.name}</label>)}</div></fieldset>}
      </Form>
    </Dialog>
  );
}
