import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./lib/auth";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Cars from "./pages/Cars";
import CarDetail from "./pages/CarDetail";
import Drivers from "./pages/Drivers";
import DriverDetail from "./pages/DriverDetail";
import Announcements from "./pages/Announcements";
import Settings from "./pages/Settings";
import InspectionAlbum from "./pages/InspectionAlbum";
import Assistant from "./pages/Assistant";
import Fines from "./pages/Fines";
import Payments from "./pages/Payments";
import PaymentDetail from "./pages/PaymentDetail";
import FineDetail from "./pages/FineDetail";
import Reports from "./pages/Reports";
import Journals from "./pages/Journals";

function Gate() {
  const { me, loading } = useAuth();
  if (loading) return <div className="center muted">Загрузка…</div>;
  if (!me) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="cars" element={<Cars />} />
        <Route path="cars/:id" element={<CarDetail />} />
        <Route path="drivers" element={<Drivers />} />
        <Route path="drivers/:id" element={<DriverDetail />} />
        <Route path="payments" element={<Payments />} />
        <Route path="payments/:id" element={<PaymentDetail />} />
        <Route path="fines" element={<Fines />} />
        <Route path="fines/:id" element={<FineDetail />} />
        <Route path="announcements" element={<Announcements />} />
        <Route path="settings" element={<Settings />} />
        {/* Старые адреса: фотоконтроль — у машин, задачи и документы — в «Настройках». */}
        <Route path="photo-inspections" element={<Navigate to="/cars" replace />} />
        <Route path="periodic" element={<Navigate to="/settings?tab=automations" replace />} />
        <Route path="documents" element={<Navigate to="/settings?tab=documents" replace />} />
        <Route path="photo-inspections/:id" element={<InspectionAlbum />} />
        <Route path="assistant" element={<Assistant />} />
        <Route path="reports" element={<Reports />} />
        <Route path="journals" element={<Journals />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Gate />
      </BrowserRouter>
    </AuthProvider>
  );
}
