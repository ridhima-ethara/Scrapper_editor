import React from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";

// Pages
import LoginPage from "@/pages/LoginPage";
import PendingPage from "@/pages/PendingPage";
import AdminDashboard from "@/pages/AdminDashboard";
import UserManagement from "@/pages/UserManagement";
import VideoDiscovery from "@/pages/VideoDiscovery";
import Submissions from "@/pages/Submissions";
import Analytics from "@/pages/Analytics";
import AuditLogs from "@/pages/AuditLogs";
import ExportPage from "@/pages/ExportPage";
import TaskerDashboard from "@/pages/TaskerDashboard";
import TaskerWorkspace from "@/pages/TaskerWorkspace";
import MyTasks from "@/pages/MyTasks";
import QRDashboard from "@/pages/QRDashboard";
import QRReviewQueue from "@/pages/QRReviewQueue";
import BypassQueue from "@/pages/BypassQueue";
import SettingsPage from "@/pages/SettingsPage";

function ProtectedRoute({ children, allowedRoles }) {
  const { user, loading } = useAuth();
  if (loading) return (
    <div className="min-h-screen bg-[#050505] flex items-center justify-center">
      <div className="text-[#94A3B8] text-sm">Loading...</div>
    </div>
  );
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "pending") return <PendingPage />;
  if (allowedRoles && !allowedRoles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}

function DashboardRouter() {
  const { user } = useAuth();
  if (!user || user.role === "pending") return null;
  if (user.role === "admin") return <AdminDashboard />;
  if (user.role === "tasker") return <TaskerDashboard />;
  if (user.role === "qr") return <QRDashboard />;
  return <PendingPage />;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<ProtectedRoute><DashboardRouter /></ProtectedRoute>} />

          {/* Admin routes */}
          <Route path="/users" element={<ProtectedRoute allowedRoles={["admin"]}><UserManagement /></ProtectedRoute>} />
          <Route path="/discovery" element={<ProtectedRoute allowedRoles={["admin"]}><VideoDiscovery /></ProtectedRoute>} />
          <Route path="/submissions" element={<ProtectedRoute allowedRoles={["admin"]}><Submissions /></ProtectedRoute>} />
          <Route path="/audit" element={<ProtectedRoute allowedRoles={["admin"]}><AuditLogs /></ProtectedRoute>} />
          <Route path="/settings" element={<ProtectedRoute allowedRoles={["admin"]}><SettingsPage /></ProtectedRoute>} />

          {/* Tasker routes */}
          <Route path="/workspace" element={<ProtectedRoute allowedRoles={["admin", "tasker"]}><TaskerWorkspace /></ProtectedRoute>} />
          <Route path="/my-tasks" element={<ProtectedRoute allowedRoles={["admin", "tasker"]}><MyTasks /></ProtectedRoute>} />

          {/* QR routes */}
          <Route path="/review-queue" element={<ProtectedRoute allowedRoles={["admin", "qr"]}><QRReviewQueue /></ProtectedRoute>} />
          <Route path="/bypass-queue" element={<ProtectedRoute allowedRoles={["admin", "qr"]}><BypassQueue /></ProtectedRoute>} />

          {/* Shared */}
          <Route path="/analytics" element={<ProtectedRoute allowedRoles={["admin", "qr"]}><Analytics /></ProtectedRoute>} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
