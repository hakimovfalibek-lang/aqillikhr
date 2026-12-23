import { rich, tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { Send, SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { ago, dateTime, when } from "../lib/format";
import { NOTIF } from "../lib/labels";
import type { Integrations } from "../lib/types";
import { Badge, Button, Dialog, Empty, Facts, Notice, PageHead, Panel, Query, useAct, useUI, Tbl } from "../ui";
import { CopyBox, KEYS, TG } from "./integrations";
import { RecipientSettings, summary, type Recipient } from "../ui/recipient";

export default function TelegramPage() {
  const { can } = useAuth(), me = useMe(), { toast } = useUI(), manage = can("integrations.manage"), demo = me.org.is_demo, [edit, setEdit] = useState<Recipient | null>(null), [code, setCode] = useState<{ command: string; bot_username: string | null } | null>(null);
  const q = useQuery({ queryKey: ["integrations"], queryFn: () => api.get<Integrations>("/integrations"),
    refetchInterval: (x) => (code || (!demo && x.state.data?.telegram.state !== "connected") ? 3_000 : 15_000) });  // ulash paytida natija darrov ko'rinsin
  const mine = !!q.data?.telegram.recipients.some((r) => r.mine && r.allowed), [oldin, setOldin] = useState(false);
  useEffect(() => { if (code && mine && !oldin) { setCode(null); toast(tx("telegram.telegramingiz_ulandi_endi_test_xabari")); } }, [code, mine, oldin, toast]);
  const link = useAct(() => api.post<{ command: string; bot_username: string | null }>("/integrations/telegram/link-code"), { done: (r) => { setOldin(mine); setCode(r); } });
  const test = useAct((recipient_id?: string) => api.post<{ queued: number }>("/integrations/telegram/test", recipient_id ? { recipient_id } : {}), { ok: (r) => tx("telegram.test_xabari_ta_qabul_qiluvchi", { 0: r.queued }), keys: KEYS });
  const patch = useAct((a: { id: string; body: unknown }) => api.patch(`/integrations/telegram/recipients/${a.id}`, a.body), { ok: tx("common.saqlandi"), keys: KEYS });
  return (
    <>
      <PageHead title={tx("common.telegram_xabarlari")} text={tx("telegram.mavjud_bot_orqali_yetkazish_hodisa")} />
      <Query q={q} rows={8}>{(d) => { const t = d.telegram; return (
        <div className="space-y-4">
          {demo && <Notice tone="amber"><b>{tx("telegram.demo")}</b> {tx("telegram.haqiqiy_telegram_xabari_yuborilmaydi_hodisa")}</Notice>}
          <Panel title={tx("common.telegram_bot")} action={<Badge of={TG} k={t.state} />}>
              <Facts items={[["Bot", t.username ? `@${t.username}` : "—"], [tx("common.oxirgi_signal"), ago(t.last_seen_at)], [tx("telegram.oxirgi_yetkazish"), dateTime(t.last_success_at)], [tx("telegram.navbat"), tx("telegram.kutmoqda_yetkazilgan_yetkazilmagan", { 0: (t.queue.queued ?? 0) + (t.queue.leased ?? 0), 1: t.queue.delivered ?? 0, 2: t.queue.failed ?? 0 })]]} />
              {t.last_error && <div className="mt-3"><Notice tone={t.state === "connected" ? "amber" : "orange"}>{rich("telegram.oxirgi_xato", { 0: when(t.last_error_at) })} {t.last_error}</Notice></div>}
              {t.rejected > 0 && <div className="mt-3"><Notice tone="orange">{rich("telegram.ta_hodisa_saytga_yozilmadi_va", { 0: t.rejected, 1: t.rejected_reason })}</Notice></div>}
              {t.state === "never" && !demo && <p className="mt-3 text-ink-2">{tx("telegram.bot_kompyuteriga_telegram_bot_kalitini")}</p>}
              {!demo && <div className="mt-4 flex flex-wrap gap-2"><Button busy={link.isPending} onClick={() => link.mutate()}><Send size={17} />{tx("telegram.mening_telegramimni_ulash")}</Button>{manage && <Button busy={test.isPending} disabled={!t.recipients.some((r) => r.allowed)} onClick={() => test.mutate(undefined)}>{tx("telegram.test_xabari_yuborish")}</Button>}</div>}
            </Panel>
          <Panel title={tx("common.xabar_oluvchilar")} flush>{t.recipients.length === 0 ? <Empty title={tx("telegram.hali_hech_kim_ulanmagan")}>{demo ? tx("telegram.demo_tashkilotda_telegram_ishlatilmaydi") : tx("telegram.har_bir_rahbar_oz_hisobidan")}</Empty> : (
            <Tbl><thead><tr><th>{tx("telegram.qabul_qiluvchi")}</th><th>{tx("telegram.qaysi_hodisalar")}</th><th>{tx("common.holat")}</th><th /></tr></thead><tbody>{t.recipients.map((r) => <tr key={r.id}><td>{r.name}{r.mine && tx("common.siz")}{r.source === "legacy_code" && <span className="block text-[0.875rem] text-ink-3">{tx("telegram.eski_botdan_kochgan_hisobga_boglanmagan")}</span>}</td>
              <td><select className="ctl max-w-52" aria-label={tx("telegram.xabar_darajasi", { 0: r.name })} disabled={!manage && !r.mine} value={r.min_severity ?? "warning"} onChange={(e) => patch.mutate({ id: r.id, body: { min_severity: e.target.value } })}><option value="warning">{tx("common.diqqat_va_kritik")}</option><option value="critical">{tx("common.faqat_kritik")}</option><option value="info">{tx("common.barcha_harakatlar")}</option></select><span className="mt-1 block text-[0.8125rem] text-ink-3">{summary(r)}</span></td>
              <td>{r.is_blocked ? <Badge tone="orange">{tx("telegram.toxtatilgan")}</Badge> : r.allowed ? <Badge tone="green">{tx("telegram.xabar_oladi")}</Badge> : <Badge>{r.is_active ? tx("telegram.ruxsati_yoq") : tx("telegram.ozi_ochirgan")}</Badge>}</td><td><div className="flex flex-wrap justify-end gap-1.5">{(manage || r.mine) && <><Button small onClick={() => setEdit(r)}><SlidersHorizontal size={15} />{tx("telegram.tune")}</Button>{!demo && r.allowed && <Button small busy={test.isPending && test.variables === r.id} onClick={() => test.mutate(r.id)}>{tx("telegram.test_one")}</Button>}</>}{manage && <Button small v="ghost" onClick={() => patch.mutate({ id: r.id, body: { is_blocked: !r.is_blocked } })}>{r.is_blocked ? tx("telegram.ruxsat_berish") : tx("common.toxtatish")}</Button>}</div></td></tr>)}</tbody></Tbl>)}{!demo && <p className="border-t border-line px-4 py-2.5 text-[0.8125rem] text-ink-3">{t.pause_seconds > 0 ? tx("telegram.pause_on", { 0: t.pause_seconds }) : tx("telegram.pause_off")}</p>}</Panel>
          <Deliveries manage={manage} />
        </div>); }}</Query>
      {edit && <RecipientSettings r={edit} kinds={q.data?.telegram.alert_kinds ?? []} onClose={() => setEdit(null)} />}
      {code && <Dialog title={tx("common.telegramni_ulash")} onClose={() => setCode(null)}><p className="mb-3">{rich("telegram.bu_buyruqni_yuboring", { 0: code.bot_username ? <a className="link" href={`https://t.me/${code.bot_username}?start=${code.command.split(" ")[1]}`} target="_blank" rel="noreferrer">@{code.bot_username}</a> : tx("telegram.to_bot") })}</p><CopyBox text={code.command} /><p className="mt-3 text-ink-2">{tx("telegram.kod_15_daqiqa_amal_qiladi")}</p></Dialog>}
    </>
  );
}

function Deliveries({ manage }: { manage: boolean }) {
  const q = useQuery({ queryKey: ["notifications"], queryFn: () => api.get<{ id: string; kind: string; status: string; attempts: number; recipient: string; event_id: string | null; report_id: string | null; event_number: number | null; last_error: string | null; created_at: string; delivered_at: string | null; next_attempt_at: string | null }[]>("/integrations/telegram/notifications"), refetchInterval: 10_000 });
  const retry = useAct((id: string) => api.post(`/integrations/telegram/notifications/${id}/retry`), { ok: tx("telegram.qayta_navbatga_qoyildi"), keys: KEYS });
  return <Panel id="xabarlar" title={tx("telegram.telegram_xabarlari_jurnali")} flush><Query q={q}>{(xs) => xs.length === 0 ? <Empty title={tx("telegram.hali_xabar_yuborilmagan")} /> : <div className="max-h-[480px] overflow-y-auto"><Tbl><thead><tr><th>{tx("telegram.xabar")}</th><th>{tx("telegram.kimga")}</th><th>{tx("common.yaratilgan")}</th><th>{tx("common.holat")}</th>{manage && <th />}</tr></thead><tbody>{xs.map((n) => <tr key={n.id}><td>{n.event_id ? <Link className="link" to={`/hodisalar/${n.event_id}`}>{rich("telegram.hodisa", { 0: n.event_number })}</Link> : n.report_id ? <Link className="link" to={`/ai-hisobotlar/${n.report_id}`}>{tx("common.ai_hisobot")}</Link> : tx("telegram.test_xabari")}{n.kind === "clip" && <span className="text-ink-3">, {tx("telegram.clip")}</span>}{n.kind === "report_xlsx" && <span className="text-ink-3">, Excel</span>}</td><td>{n.recipient}</td><td className="whitespace-nowrap">{when(n.created_at)}</td><td><Badge of={NOTIF} k={n.status} /><span className="mt-1 block text-[0.8125rem] text-ink-3">{n.status === "delivered" ? when(n.delivered_at) : tx("telegram.ta_urinish", { 0: n.attempts, 1: n.next_attempt_at ? tx("telegram.keyingisi", { 0: when(n.next_attempt_at) }) : "" })}</span>{n.last_error && n.status !== "delivered" && <span className="block text-[0.8125rem] text-orange-dark">{n.last_error}</span>}</td>{manage && <td className="text-right">{n.status === "failed" && <Button small busy={retry.isPending && retry.variables === n.id} onClick={() => retry.mutate(n.id)}>{tx("telegram.qayta_yuborish")}</Button>}</td>}</tr>)}</tbody></Tbl></div>}</Query></Panel>;
}
