import { tx } from "./lib/i18n";
import { Component, lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { Layout, may, NAV } from "./layout";
import { useAuth, useMe } from "./lib/auth";
import { ForcePassword, Login } from "./pages/login";
import { Button, Empty, Skeleton } from "./ui";

const Dashboard = lazy(() => import("./pages/dashboard"));
const Events = lazy(() => import("./pages/events"));
const EventPage = lazy(() => import("./pages/event"));
const Cameras = lazy(() => import("./pages/cameras"));
const Attendance = lazy(() => import("./pages/attendance"));
const FaceId = lazy(() => import("./pages/faceid"));
const Employees = lazy(() => import("./pages/employees"));
const EmployeePage = lazy(() => import("./pages/employee"));
const Documents = lazy(() => import("./pages/documents"));
const Payroll = lazy(() => import("./pages/payroll"));
const PeriodPage = lazy(() => import("./pages/period"));
const Integrations = lazy(() => import("./pages/integrations"));
const Settings = lazy(() => import("./pages/settings"));
const Audit = lazy(() => import("./pages/audit"));
const Monitoring = lazy(() => import("./pages/monitoring"));
const Archive = lazy(() => import("./pages/archive"));
const Shifts = lazy(() => import("./pages/shifts"));
const WarehousePage = lazy(() => import("./pages/warehouse"));
const Reconciliation = lazy(() => import("./pages/reconciliation"));
const Reports = lazy(() => import("./pages/reports"));
const Telegram = lazy(() => import("./pages/telegram"));
const Users = lazy(() => import("./pages/users"));
const Finance = lazy(() => import("./pages/finance"));
const Entries = lazy(() => import("./pages/entries"));
const Profit = lazy(() => import("./pages/profitability"));
const AiReports = lazy(() => import("./pages/ai-reports"));
const AiReport = lazy(() => import("./pages/ai-report"));
const Alerts = lazy(() => import("./pages/alerts"));

class Boundary extends Component<{ children: ReactNode }, { err: boolean }> {
  state = { err: false };
  static getDerivedStateFromError() { return { err: true }; }
  render() {
    return this.state.err ? <Empty title={tx("app.sahifani_korsatib_bolmadi")} action={<Button onClick={() => location.reload()}>{tx("app.sahifani_yangilash")}</Button>}>{tx("app.malumotlaringiz_saqlangan_yangilagandan_keyin_ham")}</Empty> : this.props.children;
  }
}

function Allow({ p, demo, children }: { p: string; demo?: boolean; children: ReactNode }) {
  const { can } = useAuth(), me = useMe();
  if (demo && may(can, p) && !me.org.is_demo) return <Empty title={tx("app.moliyaviy_tahlil_hozircha_faqat_demo")}>{tx("app.bu_modul_namuna_va_simulyatsiya")}</Empty>;
  return may(can, p) ? children : <Empty title={tx("common.bu_bolimga_ruxsatingiz_yoq")}>{tx("app.kerak_bolsa_tashkilot_egasi_yoki")}</Empty>;
}

/** Tashqi havolalar uchun qisqa manzil: /events/{id} → hodisa sahifasi. */
const EventAlias = () => <Navigate to={`/hodisalar/${useParams().id}`} replace />;

export function App() {
  const { me, loading, error, can } = useAuth(), loc = useLocation();
  if (loading) return <div className="mx-auto max-w-md pt-[30vh]"><Skeleton rows={3} /></div>;
  if (error) return <div className="pt-[25vh]"><Empty title={tx("app.serverga_ulanib_bolmadi")} action={<Button onClick={() => location.reload()}>{tx("common.qayta_urinish")}</Button>}>{error.message}</Empty></div>;
  if (!me) return <Login />;
  if (me.user.must_change_password) return <ForcePassword />;
  const home = NAV.flatMap((g) => g.items).find((x) => may(can, x.perm))?.to ?? "/sozlamalar";
  return (
    <Layout>
      <Boundary key={loc.pathname}>
        <Suspense fallback={<Skeleton />}>
          <Routes>
            <Route path="/" element={can("dashboard.view") ? <Dashboard /> : <Navigate to={home} replace />} />
            <Route path="/hodisalar" element={<Allow p="events.view"><Events /></Allow>} />
            <Route path="/hodisalar/:id" element={<Allow p="events.view"><EventPage /></Allow>} />
            <Route path="/events/:id" element={<EventAlias />} />
            <Route path="/kameralar" element={<Allow p="cameras.view"><Cameras /></Allow>} />
            <Route path="/monitoring" element={<Allow p="cameras.view+events.view"><Monitoring /></Allow>} />
            <Route path="/arxiv" element={<Allow p="events.view+evidence.view"><Archive /></Allow>} />
            <Route path="/smenalar" element={<Allow p="attendance.view"><Shifts /></Allow>} />
            <Route path="/ombor" element={<Allow p="documents.view"><WarehousePage /></Allow>} />
            <Route path="/solishtirish" element={<Allow p="events.view+documents.view"><Reconciliation /></Allow>} />
            <Route path="/hisobotlar" element={<Allow p="attendance.view"><Reports /></Allow>} />
            <Route path="/ai-hisobotlar" element={<Allow p="reports.view"><AiReports /></Allow>} />
            <Route path="/ai-hisobotlar/:id" element={<Allow p="reports.view"><AiReport /></Allow>} />
            <Route path="/moliya" element={<Allow p="finance.view" demo><Finance /></Allow>} />
            <Route path="/moliya/daromad" element={<Allow p="finance.view" demo><Entries key="income" kind="income" /></Allow>} />
            <Route path="/moliya/xarajat" element={<Allow p="finance.view" demo><Entries key="expense" kind="expense" /></Allow>} />
            <Route path="/moliya/bolinmalar" element={<Allow p="finance.view" demo><Profit /></Allow>} />
            <Route path="/telegram" element={<Allow p="integrations.view"><Telegram /></Allow>} />
            <Route path="/foydalanuvchilar" element={<Allow p="users.manage"><Users /></Allow>} />
            <Route path="/bildirishnomalar" element={<Alerts />} />
            <Route path="/davomat" element={<Allow p="attendance.view"><Attendance /></Allow>} />
            <Route path="/face-id" element={<Allow p="faceid.operate"><FaceId /></Allow>} />
            <Route path="/xodimlar" element={<Allow p="employees.view"><Employees /></Allow>} />
            <Route path="/xodimlar/:id" element={<Allow p="employees.view"><EmployeePage /></Allow>} />
            <Route path="/hujjatlar" element={<Allow p="documents.view"><Documents /></Allow>} />
            <Route path="/ish-haqi" element={<Allow p="payroll.view"><Payroll /></Allow>} />
            <Route path="/ish-haqi/:id" element={<Allow p="payroll.view"><PeriodPage /></Allow>} />
            <Route path="/integratsiyalar" element={<Allow p="integrations.view"><Integrations /></Allow>} />
            <Route path="/audit" element={<Allow p="audit.view"><Audit /></Allow>} />
            <Route path="/sozlamalar" element={<Settings />} />
            <Route path="*" element={<Empty title={tx("app.bunday_sahifa_yoq")}>{tx("app.chap_menyudan_kerakli_bolimni_tanlang")}</Empty>} />
          </Routes>
        </Suspense>
      </Boundary>
    </Layout>
  );
}
