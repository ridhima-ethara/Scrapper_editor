import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { UserCircle, Key, Eye, EyeSlash, X } from "@phosphor-icons/react";

const ROLES = ["admin", "tasker", "qr", "pending"];

export default function UserManagement() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [pwModal, setPwModal] = useState(null);
  const [newPassword, setNewPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [pwMsg, setPwMsg] = useState("");
  const [search, setSearch] = useState("");

  const fetchUsers = () => { api.get("/admin/users").then(r => setUsers(r.data)).catch(() => {}).finally(() => setLoading(false)); };
  useEffect(() => { fetchUsers(); }, []);

  const updateRole = async (userId, role) => { await api.put(`/admin/users/${userId}/role`, { role }); fetchUsers(); };
  const toggleStatus = async (userId, currentStatus) => { await api.put(`/admin/users/${userId}/status`, { status: currentStatus === "active" ? "inactive" : "active" }); fetchUsers(); };

  const resetPassword = async () => {
    if (!pwModal || newPassword.length < 6) { setPwMsg("Min 6 characters"); return; }
    try {
      await api.put(`/admin/users/${pwModal._id}/password`, { password: newPassword });
      setPwMsg("Password updated!");
      setTimeout(() => { setPwModal(null); setNewPassword(""); setPwMsg(""); }, 1500);
    } catch (err) { setPwMsg(err.response?.data?.detail || "Failed"); }
  };

  const filtered = users.filter(u => u.name?.toLowerCase().includes(search.toLowerCase()) || u.email?.toLowerCase().includes(search.toLowerCase()));

  return (
    <DashboardLayout title="User Management">
      {pwModal && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center backdrop-blur-sm" onClick={() => setPwModal(null)}>
          <div className="bg-[#0C0C0C] border border-[#1A2222] rounded-2xl p-6 w-full max-w-md mx-4 shadow-2xl" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">Reset Password</h3>
              <button onClick={() => setPwModal(null)} className="text-slate-400 hover:text-white"><X size={16} /></button>
            </div>
            <p className="text-sm text-slate-400 mb-4">For: {pwModal.email}</p>
            {pwMsg && <div className={`p-2 rounded-lg text-sm mb-3 ${pwMsg.includes("updated") ? "bg-emerald-500/10 text-emerald-300" : "bg-red-500/10 text-red-300"}`}>{pwMsg}</div>}
            <div className="relative mb-4">
              <input data-testid="new-password-input" type={showPw ? "text" : "password"} value={newPassword} onChange={e => setNewPassword(e.target.value)} placeholder="New password (min 6 chars)"
                className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 pr-10 py-2.5 focus:outline-none focus:ring-1 focus:ring-teal-500" />
              <button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white">
                {showPw ? <EyeSlash size={14} /> : <Eye size={14} />}
              </button>
            </div>
            <div className="flex gap-2">
              <button data-testid="confirm-password-reset" onClick={resetPassword} className="bg-teal-600 text-white hover:bg-teal-500 rounded-lg text-sm px-4 py-2 font-semibold transition-all">Reset</button>
              <button onClick={() => { setPwModal(null); setNewPassword(""); setPwMsg(""); }} className="text-slate-400 text-sm px-4 py-2">Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div className="space-y-4 max-w-7xl">
        <input placeholder="Search users..." value={search} onChange={e => setSearch(e.target.value)}
          className="bg-[#0C0C0C] border border-[#161A1A] rounded-lg text-sm text-white px-4 py-2.5 w-64 focus:outline-none focus:ring-1 focus:ring-teal-500 placeholder-slate-600" />

        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="users-table">
              <thead>
                <tr className="border-b border-[#161A1A]">
                  {["Name", "Email", "Role", "Status", "Tasks", "Rejected", "Actions"].map(h => (
                    <th key={h} className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {loading ? <tr><td colSpan={7} className="p-8 text-center text-slate-500">Loading...</td></tr> :
                 filtered.length === 0 ? <tr><td colSpan={7} className="p-8 text-center text-slate-600">No users found</td></tr> :
                  filtered.map((u) => (
                    <tr key={u._id} className="border-b border-[#161A1A]/50 hover:bg-white/[0.02] transition-colors text-sm text-white" data-testid={`user-row-${u._id}`}>
                      <td className="p-4 flex items-center gap-2.5"><UserCircle size={18} className="text-slate-500" />{u.name}</td>
                      <td className="p-4 text-slate-400 text-xs">{u.email}</td>
                      <td className="p-4">
                        <select data-testid={`role-select-${u._id}`} value={u.role} onChange={(e) => updateRole(u._id, e.target.value)}
                          className="bg-[#080808] border border-[#1A2222] rounded-lg text-[10px] font-semibold text-white px-2 py-1 uppercase tracking-wider focus:outline-none focus:ring-1 focus:ring-teal-500">
                          {ROLES.map(r => <option key={r} value={r}>{r}</option>)}
                        </select>
                      </td>
                      <td className="p-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${u.status === "active" ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/20" : "bg-red-500/10 text-red-300 border-red-500/20"}`}>
                          {u.status}
                        </span>
                      </td>
                      <td className="p-4 font-mono text-xs">{u.tasks_completed || 0}</td>
                      <td className="p-4 font-mono text-xs text-red-300">{u.tasks_rejected || 0}</td>
                      <td className="p-4">
                        <div className="flex gap-2">
                          <button data-testid={`reset-pw-${u._id}`} onClick={() => { setPwModal(u); setNewPassword(""); setPwMsg(""); }}
                            className="text-[10px] px-2.5 py-1 rounded-lg border border-amber-500/20 text-amber-300 hover:bg-amber-500/10 transition-all flex items-center gap-1 font-semibold">
                            <Key size={10} /> Password
                          </button>
                          <button data-testid={`toggle-status-${u._id}`} onClick={() => toggleStatus(u._id, u.status)}
                            className={`text-[10px] px-2.5 py-1 rounded-lg border transition-all font-semibold ${u.status === "active" ? "border-red-500/20 text-red-300 hover:bg-red-500/10" : "border-emerald-500/20 text-emerald-300 hover:bg-emerald-500/10"}`}>
                            {u.status === "active" ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                }
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
