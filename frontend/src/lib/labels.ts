import { tx } from "./i18n";
export type Tone = "blue" | "green" | "amber" | "orange" | "gray";
type L = Record<string, { text: string; tone: Tone }>;

export const EVENT_STATUS: L = {
  new: { text: tx("labels.yangi"), tone: "blue" }, under_review: { text: tx("labels.tekshiruvda"), tone: "amber" }, confirmed: { text: tx("labels.tasdiqlangan"), tone: "orange" },
  false_positive: { text: tx("common.notogri_signal"), tone: "gray" }, resolved: { text: tx("labels.yopilgan"), tone: "green" },
};
export const SEVERITY: L = { critical: { text: tx("common.kritik"), tone: "orange" }, warning: { text: tx("common.diqqat"), tone: "amber" }, info: { text: tx("common.malumot"), tone: "gray" } };
export const RECON: L = {
  matched: { text: tx("labels.hujjat_bilan_mos"), tone: "green" }, mismatch: { text: tx("labels.hujjatga_mos_emas"), tone: "orange" }, no_document: { text: tx("labels.hujjat_topilmadi"), tone: "orange" },
  manual_review: { text: tx("labels.qolda_tekshirish_kerak"), tone: "amber" }, not_applicable: { text: tx("labels.solishtirilmaydi"), tone: "gray" },
};
export const CRITERIA: [string, string][] = [["direction", tx("labels.yonalish")], ["warehouse", tx("common.ombor")], ["time", tx("common.vaqt")], ["quantity", tx("common.miqdor")], ["product", tx("common.mahsulot")], ["employee", tx("common.xodim")]];
export const CAMERA_STATE: L = {
  online: { text: tx("labels.onlayn"), tone: "green" }, offline: { text: tx("labels.aloqa_yoq"), tone: "orange" }, error: { text: tx("labels.kamera_xatosi"), tone: "orange" }, never: { text: tx("labels.hali_ulanmagan"), tone: "gray" },
};
export const ZONE_TYPE: Record<string, string> = { storage: tx("common.saqlash"), loading: tx("labels.yuklash"), entrance: tx("common.kirish"), restricted: tx("labels.taqiqlangan") };
export const CONFIRMED_KIND: Record<string, string> = { inventory_discrepancy: tx("labels.tovar_nomuvofiqligi"), security_breach: tx("labels.xavfsizlik_qoidasi_buzilishi"), other: tx("labels.boshqa") };
export const DOC_TYPE: Record<string, string> = { incoming: tx("common.kirim"), outgoing: tx("common.chiqim") };
export const DOC_STATUS: L = { draft: { text: tx("common.qoralama"), tone: "gray" }, posted: { text: tx("common.otkazilgan"), tone: "green" }, cancelled: { text: tx("labels.bekor_qilingan"), tone: "orange" } };
export const DOC_SOURCE: Record<string, string> = { manual: tx("common.qolda"), csv: tx("labels.csv_fayl"), xlsx: tx("labels.excel_fayl"), onec: "1C", demo: "Demo" };
export const EMP_STATUS: L = { active: { text: tx("common.faol"), tone: "green" }, on_leave: { text: tx("labels.tatilda"), tone: "amber" }, terminated: { text: tx("labels.ishdan_boshagan"), tone: "gray" } };
export const VERIFY: L = { verified: { text: tx("labels.tasdiqlangan"), tone: "green" }, pending: { text: tx("labels.tasdiq_kutmoqda"), tone: "amber" }, rejected: { text: tx("labels.rad_etilgan"), tone: "gray" } };
export const PRESENCE: L = { working: { text: tx("labels.ishda"), tone: "green" }, late: { text: tx("labels.ishda_kechikkan"), tone: "amber" }, left: { text: tx("labels.ketgan"), tone: "gray" }, absent: { text: tx("common.kelmagan"), tone: "gray" } };
export const METHOD: Record<string, string> = { face_id: tx("common.face_id"), manual: tx("common.qolda"), demo: "Demo" };
export const FACE_OUTCOME: L = {
  accepted: { text: tx("labels.tanildi"), tone: "green" }, no_face: { text: tx("labels.yuz_topilmadi"), tone: "gray" }, multiple_faces: { text: tx("labels.bir_nechta_yuz"), tone: "gray" }, too_small: { text: tx("labels.yuz_uzoqda"), tone: "gray" },
  spoof_suspected: { text: tx("labels.tiriklikdan_otmadi"), tone: "orange" }, no_match: { text: tx("labels.tanilmadi"), tone: "amber" }, error: { text: tx("common.xato"), tone: "orange" },
};
export const NOTIF: L = { queued: { text: tx("labels.navbatda"), tone: "blue" }, leased: { text: tx("labels.yuborilmoqda"), tone: "blue" }, cancelled: { text: tx("labels.bekor_qilindi"), tone: "gray" }, simulated: { text: tx("labels.demo_yuborilmagan"), tone: "gray" }, delivered: { text: tx("labels.yetkazildi"), tone: "green" }, failed: { text: tx("labels.yetkazilmadi"), tone: "orange" } };
export const PERIOD_STATUS: L = { draft: { text: tx("common.qoralama"), tone: "amber" }, finalized: { text: tx("labels.yakunlangan"), tone: "green" } };
export const HISTORY: Record<string, string> = {
  received: tx("labels.hodisa_qabul_qilindi"), status: tx("labels.holat_ozgardi"), note: tx("common.izoh"), assigned: tx("labels.masul_belgilandi"), recheck: tx("common.hujjatlar_qayta_tekshirildi"), document: tx("common.hujjat"), fallback_notified: tx("labels.telegramga_zaxira_yol_bilan_yuborilgan"), video_attached: tx("labels.video_biriktirildi"), alert_held: tx("labels.alert_held"), evidence_rejected: tx("labels.fayl_biriktirilmadi"), camera_recovered: tx("labels.kamera_qayta_ishladi"),
};
export const DAYS = [tx("labels.du"), tx("labels.se"), tx("labels.cho"), tx("labels.pa"), tx("labels.ju"), tx("labels.sha"), tx("labels.ya")];
export const ROLES: [string, string][] = [["owner", tx("common.egasi")], ["director", tx("common.direktor")], ["manager", tx("common.menejer")], ["hr", tx("common.hr_menejer")], ["accountant", tx("common.hisobchi")], ["viewer", tx("common.kuzatuvchi")]];

export const OBJECT: Record<string, string> = { person: tx("common.odam_2"), bicycle: tx("labels.velosiped"), car: tx("labels.yengil_avto"), motorcycle: tx("labels.mototsikl"), bus: tx("labels.avtobus"), truck: tx("labels.yuk_mashinasi") };
export const CATEGORY: Record<string, string> = {
  zone_breach: tx("common.zona_buzilishi"), person_appeared: tx("common.odam_2"), vehicle_detected: tx("common.transport_2"), ppe_violation: tx("labels.himoya_vositasi_demo"), fall_detected: tx("labels.yiqilish_demo"), goods_movement: tx("labels.tovar_harakati"), camera_error: tx("labels.kamera_uzilishi"), person_left: tx("labels.odam_chiqdi"), other: tx("labels.boshqa"),
};

export const FIN_STATUS: L = {
  draft: { text: tx("common.qoralama"), tone: "gray" }, pending: { text: tx("labels.tasdiq_kutmoqda"), tone: "amber" }, approved: { text: tx("labels.tasdiqlangan"), tone: "green" }, rejected: { text: tx("labels.rad_etilgan"), tone: "orange" }, reversed: { text: tx("labels.storno_qilingan"), tone: "gray" },
};
export const INCOME: Record<string, string> = { product_sales: tx("labels.mahsulot_sotuvi"), production: tx("labels.ishlab_chiqarish"), service: tx("labels.xizmat"), other_income: tx("labels.boshqa_daromad") };
export const EXPENSE: Record<string, string> = {
  payroll: tx("common.ish_haqi"), raw_materials: tx("labels.xomashyo"), utilities: tx("labels.elektr_va_kommunal"), logistics: tx("labels.transport_va_logistika"), maintenance: tx("labels.tamirlash"), equipment: tx("labels.uskuna"), warehouse_ops: tx("labels.ombor_xarajatlari"),
  inventory_loss: tx("common.inventar_zarari"), other_expense: tx("labels.boshqa_operatsion_xarajat"),
};
export const FIN_ORIGIN: Record<string, string> = { manual: tx("labels.qolda_kiritilgan"), seed: tx("labels.tarixiy_namuna"), payroll: tx("labels.ish_haqi_davri"), incident: tx("labels.kamera_hodisasi") };
export const UNIT_KIND: Record<string, string> = { workshop: tx("labels.sex"), warehouse: tx("common.ombor") };
export const REP_STATUS: L = { queued: { text: tx("labels.navbatda"), tone: "blue" }, generating: { text: tx("common.tuzilmoqda"), tone: "blue" }, generated: { text: tx("common.tuzilgan"), tone: "blue" }, validated: { text: tx("common.tekshirilgan"), tone: "green" }, failed: { text: tx("labels.tuzilmadi"), tone: "orange" } };
export const REP_DELIVERY: L = {
  published: { text: tx("labels.joylangan"), tone: "green" }, generated: { text: tx("common.tayyor"), tone: "green" }, delivered: { text: tx("labels.yetkazilgan"), tone: "green" }, queued: { text: tx("labels.navbatda"), tone: "blue" }, simulated: { text: tx("labels.demo_yuborilmagan"), tone: "gray" },
  not_linked: { text: tx("labels.telegram_ulanmagan"), tone: "gray" }, failed: { text: tx("labels.yetkazilmadi"), tone: "orange" }, cancelled: { text: tx("labels.bekor_qilingan"), tone: "gray" },
};
export const REP_CHANNEL: Record<string, string> = { website: tx("labels.sayt"), telegram: "Telegram", pdf: "PDF", xlsx: "Excel" };
export const REP_TRIGGER: Record<string, string> = { schedule: tx("labels.jadval_boyicha"), manual: tx("labels.qolda_soralgan"), event: tx("labels.kritik_hodisa_sababli"), demo: tx("labels.demo_qolda_tuzilgan") };
