import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { UserCircle, ShieldCheck, Prohibit, CheckCircle } from "@phosphor-icons/react";

const ROLES = ["admin", "tasker", "qr", "pending"];

export default function UserManagement() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);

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

  const roleBadge = (role) => ({
    admin: "bg-[#0D9488]/10 text-[#5EEAD4] border-[#0D9488]/30",
    tasker: "bg-[#F59E0B]/10 text-[#FCD34D] border-[#F59E0B]/30",
    qr: "bg-[#6366F1]/10 text-[#A5B4FC] border-[#6366F1]/30",
    pending: "bg-[#94A3B8]/10 text-[#94A3B8] border-[#94A3B8]/30"
  }[role] || "");

  return (
    <DashboardLayout title="User Management">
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
                      <button
                        data-testid={`toggle-status-${u._id}`}
                        onClick={() => toggleStatus(u._id, u.status)}
                        className={`text-xs px-2 py-1 rounded-sm border transition-colors ${u.status === "active" ? "border-[#EF4444]/30 text-[#FCA5A5] hover:bg-[#EF4444]/10" : "border-[#10B981]/30 text-[#5EEAD4] hover:bg-[#10B981]/10"}`}
                      >
                        {u.status === "active" ? "Deactivate" : "Activate"}
                      </button>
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
