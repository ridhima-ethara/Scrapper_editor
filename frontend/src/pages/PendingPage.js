import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { Clock, SignOut } from "@phosphor-icons/react";
import { useNavigate } from "react-router-dom";

export default function PendingPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#050505] flex items-center justify-center">
      <div className="max-w-md mx-4 text-center">
        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-8">
          <Clock size={48} className="text-[#F59E0B] mx-auto mb-4" weight="duotone" />
          <h2 className="text-2xl font-bold text-[#F8FAFC] mb-2" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
            Awaiting Role Assignment
          </h2>
          <p className="text-[#94A3B8] text-sm mb-6">
            Hi {user?.name}, your account has been created. Please wait for an admin to assign you a role (Tasker or Quality Reviewer).
          </p>
          <p className="text-[#475569] text-xs mb-6">{user?.email}</p>
          <button
            data-testid="pending-logout"
            onClick={handleLogout}
            className="flex items-center gap-2 mx-auto text-[#94A3B8] hover:text-[#EF4444] transition-colors text-sm"
          >
            <SignOut size={16} /> Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
