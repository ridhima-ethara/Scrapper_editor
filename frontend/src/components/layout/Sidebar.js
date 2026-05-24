import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { NavLink, useNavigate, useLocation } from "react-router-dom";
import {
  ChartBar, Users, VideoCamera, ListChecks,
  ClockCounterClockwise, SignOut, ShieldCheck, Gauge,
  FilmStrip, Queue, Binoculars, GearSix
} from "@phosphor-icons/react";

const adminLinks = [
  { to: "/", icon: Gauge, label: "Dashboard" },
  { to: "/users", icon: Users, label: "User Management" },
  { to: "/discovery", icon: Binoculars, label: "Video Discovery" },
  { to: "/submissions", icon: ListChecks, label: "Submissions" },
  { to: "/exports", icon: VideoCamera, label: "Exports" },
  { to: "/analytics", icon: ChartBar, label: "Analytics" },
  { to: "/audit", icon: ClockCounterClockwise, label: "Audit Logs" },
  { to: "/settings", icon: GearSix, label: "Settings" },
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

  const handleLogout = async () => { await logout(); navigate("/login"); };
  const role = user?.role || "pending";
  const links = role === "admin" ? adminLinks : role === "tasker" ? taskerLinks : role === "qr" ? qrLinks : [];
  const roleLabel = { admin: "Admin", tasker: "Tasker", qr: "Quality Reviewer", pending: "Pending" }[role] || role;
  const roleBadge = {
    admin: "bg-teal-500/15 text-teal-300 border-teal-500/30",
    tasker: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    qr: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    pending: "bg-slate-500/15 text-slate-400 border-slate-500/30"
  }[role] || "";

  return (
    <aside data-testid="sidebar" className="bg-[#080808] border-r border-[#151919] flex flex-col h-screen sticky top-0 overflow-y-auto">
      <div className="px-5 pt-6 pb-4">
        <h1 className="text-xl font-bold text-white tracking-tight">
          Ethara<span className="text-teal-400">.</span>AI
        </h1>
      </div>

      <div className="px-5 pb-5 border-b border-[#151919]">
        <p className="text-sm text-white font-medium truncate">{user?.name}</p>
        <p className="text-xs text-slate-500 truncate mt-0.5">{user?.email}</p>
        <span className={`inline-block mt-2 px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider border ${roleBadge}`}>
          {roleLabel}
        </span>
      </div>

      <nav className="flex flex-col gap-0.5 flex-1 p-3">
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to} to={to} end={to === "/"}
            data-testid={`nav-${label.toLowerCase().replace(/\s+/g, '-')}`}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                isActive
                  ? "bg-teal-500/10 text-teal-300 shadow-sm shadow-teal-500/5"
                  : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
              }`
            }
          >
            <Icon size={18} weight={location.pathname === to ? "fill" : "regular"} />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="p-3 border-t border-[#151919]">
        <button data-testid="logout-button" onClick={handleLogout}
          className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-slate-400 hover:text-red-400 hover:bg-red-500/5 transition-all w-full">
          <SignOut size={18} /> Sign Out
        </button>
      </div>
    </aside>
  );
}
