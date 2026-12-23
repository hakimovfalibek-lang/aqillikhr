import { tx } from "../lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ZONE_TYPE } from "../lib/labels";
import { Badge, cx, Empty, LinkButton, PageHead, Panel, Query, Tbl } from "../ui";

interface W {
  id: string; code: string; name: string; address: string | null; work_start: string; work_end: string; open_now: boolean; is_active: boolean; documents_7d: { incoming: number; outgoing: number }; cameras: number | null; present: number | null; events_today: number | null; open_incidents: number | null;
  zones: { camera: string; camera_id: string; zone: string | null; zone_type: string; restricted: string[] }[];
}
export default function WarehousePage() {
  const { can } = useAuth(), q = useQuery({ queryKey: ["warehouses", "overview"], queryFn: () => api.get<W[]>("/warehouses/overview"), refetchInterval: 30_000 });
  return (
    <>
      <PageHead title={tx("common.ombor_korinishi")} text={tx("warehouse.har_ombor_boyicha_kuzatuv_odamlar")}>{can("org.manage") && <LinkButton to="/sozlamalar?tab=omborlar">{tx("warehouse.omborlarni_sozlash")}</LinkButton>}</PageHead>
      <Query q={q} rows={8}>{(xs) => xs.length === 0 ? <Panel><Empty title={tx("common.ombor_qoshilmagan")} action={can("org.manage") && <LinkButton v="primary" to="/sozlamalar?tab=omborlar">{tx("common.ombor_qoshish")}</LinkButton>} /></Panel> : <div className="space-y-4">{xs.map((w) => {
        const nums = ([[tx("monitoring.ochiq_hodisalar"), w.open_incidents, `/hodisalar?warehouse_id=${w.id}&status=new&status=under_review`, !!w.open_incidents], [tx("warehouse.bugungi_qaydlar"), w.events_today, `/hodisalar?scope=all&warehouse_id=${w.id}`], [tx("dashboard.hozir_ishda"), w.present, "/davomat"], [tx("common.kameralar"), w.cameras, "/kameralar"], [tx("warehouse.kirim_7_kun"), w.documents_7d.incoming, `/hujjatlar?doc_type=incoming&warehouse_id=${w.id}`], [tx("warehouse.chiqim_7_kun"), w.documents_7d.outgoing, `/hujjatlar?doc_type=outgoing&warehouse_id=${w.id}`]] as [string, number | null, string, boolean?][]).filter((x) => x[1] !== null);
        return (
          <Panel key={w.id} flush title={<span className="flex flex-wrap items-center gap-x-3 gap-y-1">{w.name}<Badge tone={w.open_now ? "green" : "gray"}>{w.open_now ? tx("warehouse.hozir_ish_vaqti") : tx("warehouse.hozir_yopiq")}</Badge></span>} action={<span className="text-[0.875rem] text-ink-3">{w.work_start.slice(0, 5)}–{w.work_end.slice(0, 5)}</span>}>
            {w.address && <p className="flex items-center gap-1.5 border-b border-line px-4 py-2 text-[0.875rem] text-ink-3"><MapPin size={15} />{w.address}</p>}
            <div className="grid grid-cols-2 gap-px bg-line sm:grid-cols-3 xl:grid-cols-6">{nums.map(([t, v, to, hot]) => <Link key={t} to={to} className="bg-panel px-4 py-3 hover:bg-raised"><span className="block text-[0.875rem] text-ink-2">{t}</span><span className={cx("num mt-1 block text-[1.75rem]", hot && "text-orange-dark")}>{v}</span></Link>)}</div>
            {w.zones.length > 0 && <div className="border-t border-line"><Tbl><thead><tr><th>{tx("common.zona")}</th><th>{tx("common.kamera")}</th><th>{tx("common.turi")}</th><th>{tx("warehouse.taqiqlangan_hududlar")}</th></tr></thead><tbody>{w.zones.map((z) => <tr key={z.camera_id}><td>{z.zone ?? tx("warehouse.nomlanmagan")}</td><td><Link className="link" to={`/monitoring?kamera=${z.camera_id}`}>{z.camera}</Link></td><td>{ZONE_TYPE[z.zone_type]}</td><td>{z.restricted.length ? z.restricted.join(", ") : <span className="text-ink-3">{tx("warehouse.chizilmagan")}</span>}</td></tr>)}</tbody></Tbl></div>}
          </Panel>);
      })}</div>}</Query>
    </>
  );
}
