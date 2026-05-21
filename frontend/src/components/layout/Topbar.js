import React, { useState, useRef, useEffect } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { Bell, CaretDown, ArrowsLeftRight, Check } from "@phosphor-icons/react";

const ROLE_LABELS = {
  admin: "Admin",
  tasker: "Tasker",
  qr: "Quality Reviewer",
  pending: "Pending",
};

export default function Topbar({ title }) {
  const { user, switchRole } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [switching, setSwitching] = useState(false);
  const menuRef = useRef(null);

  const roles = user?.roles || (user?.role ? [user.role] : []);
  const activeRole = user?.role;
  const hasMultiple = roles.length > 1;

  useEffect(() => {
    if (!open) return;
    const onClick = (e) => { if (menuRef.current && !menuRef.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  const handleSwitch = async (role) => {
    if (role === activeRole) { setOpen(false); return; }
    setSwitching(true);
    try {
      await switchRole(role);
      setOpen(false);
      // Bounce to the home route so the sidebar repopulates with the new role's links.
      navigate("/");
    } finally {
      setSwitching(false);
    }
  };

  return (
    <header data-testid="topbar" className="h-14 border-b border-[#151919] bg-[#050505]/90 backdrop-blur-xl flex items-center justify-between px-6 sticky top-0 z-40">
      <h2 className="text-base font-semibold text-white tracking-tight">{title}</h2>
      <div className="flex items-center gap-3">
        {hasMultiple && (
          <div className="relative" ref={menuRef}>
            <button
              data-testid="role-switcher-trigger"
              onClick={() => setOpen(v => !v)}
              disabled={switching}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/[0.04] border border-[#1A2222] text-xs text-slate-200 hover:bg-white/[0.08] transition-all"
            >
              <ArrowsLeftRight size={12} className="text-teal-400" />
              <span className="font-semibold">{ROLE_LABELS[activeRole] || activeRole}</span>
              <CaretDown size={10} className={`transition-transform ${open ? "rotate-180" : ""}`} />
            </button>
            {open && (
              <div data-testid="role-switcher-menu" className="absolute right-0 mt-1.5 w-56 rounded-xl bg-[#0C0C0C] border border-[#1A2222] shadow-2xl shadow-black/50 overflow-hidden z-50 animate-in">
                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold px-4 pt-3 pb-1.5">Switch dashboard</p>
                {roles.map(r => (
                  <button
                    key={r}
                    data-testid={`role-switcher-option-${r}`}
                    onClick={() => handleSwitch(r)}
                    className={`w-full flex items-center justify-between px-4 py-2.5 text-sm text-left transition-colors ${r === activeRole ? "bg-teal-500/10 text-teal-300" : "text-slate-300 hover:bg-white/[0.04]"}`}
                  >
                    <span>{ROLE_LABELS[r] || r}</span>
                    {r === activeRole && <Check size={12} weight="bold" />}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        <button data-testid="notifications-btn" className="w-8 h-8 rounded-lg bg-white/[0.04] flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/[0.08] transition-all">
          <Bell size={16} />
        </button>
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-teal-500 to-teal-700 flex items-center justify-center text-white text-xs font-bold shadow-lg shadow-teal-500/20">
          {user?.name?.[0]?.toUpperCase() || "U"}
        </div>
      </div>
    </header>
  );
}
