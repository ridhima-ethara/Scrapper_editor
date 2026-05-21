import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { NavLink, useNavigate, useLocation } from "react-router-dom";
import {
  ChartBar, Users, VideoCamera, ListChecks, Export, ClockCounterClockwise,
  SignOut, ShieldCheck, Gauge, FilmStrip, Queue, Binoculars
} from "@phosphor-icons/react";

const adminLinks = [
  { to: "/", icon: Gauge, label: "Dashboard" },
  { to: "/users", icon: Users, label: "User Management" },
  { to: "/discovery", icon: Binoculars, label: "Video Discovery" },
  { to: "/submissions", icon: ListChecks, label: "Submissions" },
  { to: "/analytics", icon: ChartBar, label: "Analytics" },
  { to: "/audit", icon: ClockCounterClockwise, label: "Audit Logs" },
  { to: "/export", icon: Export, label: "Export" },
];

const taskerLinks = [
  { to: "/", icon: Gauge, label: "Dashboard" },
  { to: "/workspace", icon: FilmStrip, label: "Workspace" },
  { to: "/my-tasks", icon: ListChecks, label: "My Tasks" },
];

const qrLinks = [
  { to: "/", icon: Gauge, label: "Dashboard" },
  { to: "/review-queue", icon: Queue, label: "Review Queue" },
  { to: "/bypass-queue", icon: ShieldCheck, label: "Bypass Requests" },
  { to: "/analytics", icon: ChartBar, label: "Analytics" },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const role = user?.role || "pending";
  const links = role === "admin" ? adminLinks : role === "tasker" ? taskerLinks : role === "qr" ? qrLinks : [];

  const roleLabel = { admin: "Admin", tasker: "Tasker", qr: "Quality Reviewer", pending: "Pending" }[role] || role;
  const roleBadge = {
    admin: "bg-[#0D9488]/10 text-[#5EEAD4] border-[#0D9488]/30",
    tasker: "bg-[#F59E0B]/10 text-[#FCD34D] border-[#F59E0B]/30",
    qr: "bg-[#6366F1]/10 text-[#A5B4FC] border-[#6366F1]/30",
    pending: "bg-[#94A3B8]/10 text-[#94A3B8] border-[#94A3B8]/30"
  }[role] || "";

  return (
    <aside data-testid="sidebar" className="bg-[#050505] border-r border-[#1A2222] p-4 flex flex-col gap-6 h-screen sticky top-0 overflow-y-auto">
      <div className="px-2">
        <h1 className="text-xl font-bold text-[#F8FAFC] tracking-tight" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
          Ethara<span className="text-[#0D9488]">.</span>AI
        </h1>
      </div>

      <div className="px-2">
        <p className="text-sm text-[#F8FAFC] font-medium truncate">{user?.name}</p>
        <p className="text-xs text-[#475569] truncate">{user?.email}</p>
        <span className={`inline-block mt-1.5 px-2 py-0.5 rounded-sm text-xs border ${roleBadge}`}>
          {roleLabel}
        </span>
      </div>

      <nav className="flex flex-col gap-1 flex-1">
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            data-testid={`nav-${label.toLowerCase().replace(/\s+/g, '-')}`}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-sm text-sm transition-colors ${
                isActive
                  ? "bg-[#0D9488]/10 text-[#5EEAD4] border-l-2 border-[#0D9488]"
                  : "text-[#94A3B8] hover:text-[#F8FAFC] hover:bg-[#141414]"
              }`
            }
          >
            <Icon size={18} weight={location.pathname === to ? "duotone" : "regular"} />
            {label}
          </NavLink>
        ))}
      </nav>

      <button
        data-testid="logout-button"
        onClick={handleLogout}
        className="flex items-center gap-3 px-3 py-2 rounded-sm text-sm text-[#94A3B8] hover:text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
      >
        <SignOut size={18} />
        Sign Out
      </button>
    </aside>
  );
}
