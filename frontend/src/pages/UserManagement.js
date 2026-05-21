import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { UserCircle, Key, Eye, EyeSlash } from "@phosphor-icons/react";

const ROLES = ["admin", "tasker", "qr", "pending"];

export default function UserManagement() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [pwModal, setPwModal] = useState(null);
  const [newPassword, setNewPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [pwMsg, setPwMsg] = useState("");

  const fetchUsers = () => {
    api.get("/admin/users").then(r => setUsers(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => { fetchUsers(); }, []);

  const updateRole = async (userId, role) => {
    await api.put(`/admin/users/${userId}/role`, { role });
    fetchUsers();
  };

  const toggleStatus = async (userId, currentStatus) => {
    const newStatus = currentStatus === "active" ? "inactive" : "active";
    await api.put(`/admin/users/${userId}/status`, { status: newStatus });
    fetchUsers();
  };

  const resetPassword = async () => {
    if (!pwModal || newPassword.length < 6) {
      setPwMsg("Password must be at least 6 characters");
      return;
    }
    try {
      await api.put(`/admin/users/${pwModal._id}/password`, { password: newPassword });
      setPwMsg("Password updated!");
      setTimeout(() => { setPwModal(null); setNewPassword(""); setPwMsg(""); }, 1500);
    } catch (err) {
      setPwMsg(err.response?.data?.detail || "Failed to reset password");
    }
  };

  return (
    <DashboardLayout title="User Management">
      {/* Password Reset Modal */}
      {pwModal && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center" onClick={() => setPwModal(null)}>
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6 w-full max-w-md mx-4" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-semibold text-[#F8FAFC] mb-1" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>Reset Password</h3>
            <p className="text-sm text-[#94A3B8] mb-4">For: {pwModal.email}</p>
            {pwMsg && <div className={`p-2 rounded-sm text-sm mb-3 ${pwMsg.includes("updated") ? "bg-[#10B981]/10 text-[#5EEAD4]" : "bg-[#EF4444]/10 text-[#FCA5A5]"}`}>{pwMsg}</div>}
            <div className="relative mb-4">
              <input
                data-testid="new-password-input"
                type={showPw ? "text" : "password"}
                value={newPassword}
                onChange={e => setNewPassword(e.target.value)}
                placeholder="New password (min 6 chars)"
                className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 pr-10 py-2.5"
              />
              <button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-3 top-1/2 -translate-y-1/2 text-[#475569] hover:text-[#F8FAFC]">
                {showPw ? <EyeSlash size={16} /> : <Eye size={16} />}
              </button>
            </div>
            <div className="flex gap-2">
              <button data-testid="confirm-password-reset" onClick={resetPassword} className="bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm text-sm px-4 py-2 font-medium">Reset Password</button>
              <button onClick={() => { setPwModal(null); setNewPassword(""); setPwMsg(""); }} className="text-[#94A3B8] hover:text-[#F8FAFC] text-sm px-4 py-2">Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full" data-testid="users-table">
            <thead>
              <tr className="border-b border-[#1A2222]">
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Name</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Email</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Role</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Status</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Tasks Done</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Rejected</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={7} className="p-6 text-center text-[#94A3B8]">Loading...</td></tr>
              ) : users.length === 0 ? (
                <tr><td colSpan={7} className="p-6 text-center text-[#94A3B8]">No users found</td></tr>
              ) : (
                users.map((u) => (
                  <tr key={u._id} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]" data-testid={`user-row-${u._id}`}>
                    <td className="p-3 flex items-center gap-2">
                      <UserCircle size={20} className="text-[#94A3B8]" />
                      {u.name}
                    </td>
                    <td className="p-3 text-[#94A3B8]">{u.email}</td>
                    <td className="p-3">
                      <select
                        data-testid={`role-select-${u._id}`}
                        value={u.role}
                        onChange={(e) => updateRole(u._id, e.target.value)}
                        className="bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-xs text-[#F8FAFC] px-2 py-1 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]"
                      >
                        {ROLES.map(r => <option key={r} value={r}>{r.toUpperCase()}</option>)}
                      </select>
                    </td>
                    <td className="p-3">
                      <span className={`px-2 py-0.5 rounded-sm text-xs border ${u.status === "active" ? "bg-[#10B981]/10 text-[#5EEAD4] border-[#10B981]/30" : "bg-[#EF4444]/10 text-[#FCA5A5] border-[#EF4444]/30"}`}>
                        {u.status}
                      </span>
                    </td>
                    <td className="p-3">{u.tasks_completed || 0}</td>
                    <td className="p-3">{u.tasks_rejected || 0}</td>
                    <td className="p-3">
                      <div className="flex gap-2">
                        <button
                          data-testid={`reset-pw-${u._id}`}
                          onClick={() => { setPwModal(u); setNewPassword(""); setPwMsg(""); }}
                          className="text-xs px-2 py-1 rounded-sm border border-[#F59E0B]/30 text-[#FCD34D] hover:bg-[#F59E0B]/10 transition-colors flex items-center gap-1"
                        >
                          <Key size={12} /> Password
                        </button>
                        <button
                          data-testid={`toggle-status-${u._id}`}
                          onClick={() => toggleStatus(u._id, u.status)}
                          className={`text-xs px-2 py-1 rounded-sm border transition-colors ${u.status === "active" ? "border-[#EF4444]/30 text-[#FCA5A5] hover:bg-[#EF4444]/10" : "border-[#10B981]/30 text-[#5EEAD4] hover:bg-[#10B981]/10"}`}
                        >
                          {u.status === "active" ? "Deactivate" : "Activate"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </DashboardLayout>
  );
}
