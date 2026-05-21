import React, { useEffect, useRef, useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { SignOut, IdentificationCard, UserGear, ShieldCheck } from "@phosphor-icons/react";

const ROLE_LABELS = { admin: "Admin", tasker: "Tasker", qr: "Quality Reviewer", pending: "Pending" };

export default function ProfileMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const fn = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", fn);
    return () => document.removeEventListener("mousedown", fn);
  }, [open]);

  if (!user) return null;

  const initials = (user.name || user.email || "U")
    .split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join("");
  const roles = user.roles && user.roles.length ? user.roles : [user.role].filter(Boolean);

  return (
    <div className="relative" ref={ref}>
      <button
        data-testid="profile-trigger"
        onClick={() => setOpen(v => !v)}
        className="w-8 h-8 rounded-lg bg-gradient-to-br from-teal-500 to-teal-700 flex items-center justify-center text-white text-xs font-bold shadow-lg shadow-teal-500/20 hover:shadow-teal-500/40 transition-all"
        aria-label="Account menu"
      >
        {initials}
      </button>

      {open && (
        <div data-testid="profile-menu" className="absolute right-0 mt-2 w-72 rounded-xl bg-[#0C0C0C] border border-[#1A2222] shadow-2xl shadow-black/50 overflow-hidden z-50 animate-in">
          <div className="px-4 py-4 border-b border-[#151919] flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 flex items-center justify-center text-white text-sm font-bold shadow-lg shadow-teal-500/20">
              {initials}
            </div>
            <div className="min-w-0">
              <p data-testid="profile-name" className="text-sm font-semibold text-white truncate">{user.name || "—"}</p>
              <p data-testid="profile-email" className="text-xs text-slate-400 truncate">{user.email}</p>
            </div>
          </div>

          <div className="px-4 py-3 border-b border-[#151919] space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Active role</p>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/30 font-semibold uppercase">
                {ROLE_LABELS[user.role] || user.role}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">All roles</p>
              <div className="flex gap-1 flex-wrap justify-end">
                {roles.map(r => (
                  <span key={r} className="text-[10px] px-2 py-0.5 rounded-full bg-white/[0.04] text-slate-300 border border-white/[0.06]">
                    {ROLE_LABELS[r] || r}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex items-center justify-between">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Status</p>
              <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold uppercase ${user.status === "active" ? "bg-emerald-500/10 text-emerald-300 border border-emerald-500/30" : "bg-red-500/10 text-red-300 border border-red-500/30"}`}>
                {user.status}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Tasks completed</p>
              <span className="text-xs font-mono text-white">{user.tasks_completed ?? 0}</span>
            </div>
          </div>

          <div className="py-2">
            {user.role === "admin" && (
              <button
                onClick={() => { setOpen(false); navigate("/users"); }}
                className="w-full flex items-center gap-3 px-4 py-2 text-sm text-slate-300 hover:bg-white/[0.04] transition-colors"
              >
                <UserGear size={14} /> Manage users
              </button>
            )}
            <button
              onClick={() => { setOpen(false); navigate("/audit"); }}
              className="w-full flex items-center gap-3 px-4 py-2 text-sm text-slate-300 hover:bg-white/[0.04] transition-colors"
            >
              <IdentificationCard size={14} /> Activity log
            </button>
            {user.role === "admin" && (
              <button
                onClick={() => { setOpen(false); navigate("/settings"); }}
                className="w-full flex items-center gap-3 px-4 py-2 text-sm text-slate-300 hover:bg-white/[0.04] transition-colors"
              >
                <ShieldCheck size={14} /> Platform settings
              </button>
            )}
            <button
              data-testid="profile-signout"
              onClick={async () => { setOpen(false); await logout(); navigate("/login"); }}
              className="w-full flex items-center gap-3 px-4 py-2 text-sm text-red-300 hover:bg-red-500/10 transition-colors mt-1 border-t border-[#151919]"
            >
              <SignOut size={14} /> Sign out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
