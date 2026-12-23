import { tx } from "../lib/i18n";
import { PageHead, Panel, Tbl } from "../ui";
import { Users } from "./settings";

const MATRIX: [string, string][] = [
  [tx("common.egasi"), tx("users.tashkilotni_toliq_boshqaradi")], [tx("common.direktor"), tx("users.barcha_bolimlar_egani_ozgartira_yoki")], [tx("common.menejer"), tx("users.kamera_hodisa_hujjat_va_davomat")],
  [tx("common.hr_menejer"), tx("users.xodimlar_stavka_davomat_va_face")], [tx("common.hisobchi"), tx("users.ish_haqi_va_hujjatlar_kamera")], [tx("common.kuzatuvchi"), tx("users.faqat_koradi_dalil_rasmlari_va")],
];
export default function UsersPage() {
  return <><PageHead title={tx("users.foydalanuvchilar_va_rollar")} text={tx("users.ruxsat_serverda_tekshiriladi_menyu_faqat")} /><div className="space-y-4"><Users /><Panel title={tx("users.rollar_nima_qila_oladi")} flush><Tbl><thead><tr><th>{tx("common.rol")}</th><th>{tx("users.ruxsat")}</th></tr></thead><tbody>{MATRIX.map(([r, t]) => <tr key={r}><td className="font-medium whitespace-nowrap">{r}</td><td>{t}</td></tr>)}</tbody></Tbl></Panel></div></>;
}
