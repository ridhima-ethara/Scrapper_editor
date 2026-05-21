import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { Bell } from "@phosphor-icons/react";

export default function Topbar({ title }) {
  const { user } = useAuth();
  return (
    <header data-testid="topbar" className="h-14 border-b border-[#1A2222] bg-[#050505]/80 backdrop-blur-xl flex items-center justify-between px-6 sticky top-0 z-40">
      <h2 className="text-lg font-semibold text-[#F8FAFC] tracking-tight" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
        {title}
      </h2>
      <div className="flex items-center gap-4">
        <button data-testid="notifications-btn" className="text-[#94A3B8] hover:text-[#F8FAFC] transition-colors relative">
          <Bell size={20} />
        </button>
        <div className="w-8 h-8 rounded-sm bg-[#0D9488] flex items-center justify-center text-white text-sm font-medium">
          {user?.name?.[0]?.toUpperCase() || "U"}
        </div>
      </div>
    </header>
  );
}
