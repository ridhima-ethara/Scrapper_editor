import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { Bell } from "@phosphor-icons/react";

export default function Topbar({ title }) {
  const { user } = useAuth();
  return (
    <header data-testid="topbar" className="h-14 border-b border-[#151919] bg-[#050505]/90 backdrop-blur-xl flex items-center justify-between px-6 sticky top-0 z-40">
      <h2 className="text-base font-semibold text-white tracking-tight">{title}</h2>
      <div className="flex items-center gap-3">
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
