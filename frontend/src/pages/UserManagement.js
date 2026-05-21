import React, { useEffect, useRef, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { UserCircle, Key, Eye, EyeSlash, X, Check, CaretDown, UserPlus, Users as UsersIcon } from "@phosphor-icons/react";

const ROLES = ["admin", "tasker", "qr", "pending"];
const ASSIGNABLE_ROLES = ["admin", "tasker", "qr"]; // 'pending' isn't usually a bulk target
const ROLE_LABELS = { admin: "Admin", tasker: "Tasker", qr: "QR", pending: "Pending" };
const ROLE_BADGE = {
  admin:   "bg-teal-500/10 text-teal-300 border-teal-500/30",
  tasker:  "bg-amber-500/10 text-amber-300 border-amber-500/30",
  qr:      "bg-indigo-500/10 text-indigo-300 border-indigo-500/30",
  pending: "bg-slate-500/10 text-slate-400 border-slate-500/30",
};

/**
 * Multi-select role picker (checkbox popover).
 * Sends the chosen list of roles to PUT /admin/users/:id/role { roles: [...] }.
 */
function RoleMultiSelect({ user, onChange }) {
  const initial = user.roles && user.roles.length ? user.roles : (user.role ? [user.role] : []);
  const [selected, setSelected] = useState(initial);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const fn = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", fn);
    return () => document.removeEventListener("mousedown", fn);
  }, [open]);

  // Re-sync local state if parent refetches users
  useEffect(() => { setSelected(initial); /* eslint-disable-next-line */ }, [user._id, user.roles?.join(","), user.role]);

  const toggle = (r) => {
    setSelected(prev => prev.includes(r) ? prev.filter(x => x !== r) : [...prev, r]);
  };

  const save = async () => {
    if (selected.length === 0) return;
    setSaving(true);
    try {
      await api.put(`/admin/users/${user._id}/role`, { roles: selected });
      setOpen(false);
      onChange?.();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="relative" ref={ref}>
      <button
        data-testid={`role-multiselect-${user._id}`}
        onClick={() => setOpen(v => !v)}
        className="flex items-center gap-1.5 bg-[#080808] border border-[#1A2222] rounded-lg px-2.5 py-1 text-xs hover:border-teal-500/40 transition-all min-w-[8rem]"
      >
        <div className="flex flex-wrap gap-1 flex-1">
          {(user.roles && user.roles.length ? user.roles : [user.role]).filter(Boolean).map(r => (
            <span key={r} className={`px-1.5 py-0.5 rounded text-[9px] font-semibold uppercase border ${ROLE_BADGE[r] || ""}`}>
              {ROLE_LABELS[r] || r}
            </span>
          ))}
        </div>
        <CaretDown size={10} className={`text-slate-400 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-1.5 w-52 rounded-xl bg-[#0C0C0C] border border-[#1A2222] shadow-2xl shadow-black/50 overflow-hidden animate-in">
          <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold px-4 pt-3 pb-1.5">Assign Roles</p>
          {ROLES.map(r => (
            <label key={r} className="flex items-center justify-between px-4 py-2 text-sm text-slate-300 hover:bg-white/[0.04] cursor-pointer">
              <span className="capitalize">{ROLE_LABELS[r] || r}</span>
              <input
                type="checkbox"
                data-testid={`role-option-${user._id}-${r}`}
                checked={selected.includes(r)}
                onChange={() => toggle(r)}
                className="accent-teal-500 w-4 h-4"
              />
            </label>
          ))}
          <div className="p-2 border-t border-[#1A2222] flex gap-2">
            <button
              data-testid={`role-save-${user._id}`}
              onClick={save}
              disabled={saving || selected.length === 0}
              className="flex-1 bg-teal-600 text-white text-xs font-semibold px-3 py-1.5 rounded-lg disabled:opacity-40 hover:bg-teal-500 transition-all flex items-center justify-center gap-1"
            >
              <Check size={12} /> {saving ? "Saving..." : "Save"}
            </button>
            <button onClick={() => { setSelected(initial); setOpen(false); }} className="text-slate-400 text-xs px-3 py-1.5">Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function UserManagement() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [pwModal, setPwModal] = useState(null);
  const [newPassword, setNewPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [pwMsg, setPwMsg] = useState("");
  const [search, setSearch] = useState("");
  // Tab: "all" or "pending". The pending tab also enables bulk select.
  const [tab, setTab] = useState("all");
  // Bulk-select state — keyed on _id (only meaningful inside the pending tab).
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [bulkRoles, setBulkRoles] = useState(["tasker"]);
  const [bulkSaving, setBulkSaving] = useState(false);
  const [bulkMsg, setBulkMsg] = useState("");

  const fetchUsers = () => {
    api.get("/admin/users").then(r => setUsers(r.data)).catch(() => {}).finally(() => setLoading(false));
  };
  useEffect(() => { fetchUsers(); }, []);
  // Reset bulk state whenever the tab or user list changes.
  useEffect(() => { setSelectedIds(new Set()); setBulkMsg(""); }, [tab, users.length]);

  const toggleStatus = async (userId, currentStatus) => {
    await api.put(`/admin/users/${userId}/status`, { status: currentStatus === "active" ? "inactive" : "active" });
    fetchUsers();
  };

  const resetPassword = async () => {
    if (!pwModal || newPassword.length < 6) { setPwMsg("Min 6 characters"); return; }
    try {
      await api.put(`/admin/users/${pwModal._id}/password`, { password: newPassword });
      setPwMsg("Password updated!");
      setTimeout(() => { setPwModal(null); setNewPassword(""); setPwMsg(""); }, 1500);
    } catch (err) { setPwMsg(err.response?.data?.detail || "Failed"); }
  };

  // Helper: a user "is pending" if any of their roles is 'pending' OR they have no real role yet.
  const isPending = (u) => {
    const rs = u.roles && u.roles.length ? u.roles : [u.role].filter(Boolean);
    return rs.length === 0 || rs.every(r => r === "pending") || rs.includes("pending");
  };

  const visible = users.filter(u =>
    (tab === "pending" ? isPending(u) : true) &&
    (u.name?.toLowerCase().includes(search.toLowerCase()) ||
     u.email?.toLowerCase().includes(search.toLowerCase()))
  );

  const allSelected = visible.length > 0 && visible.every(u => selectedIds.has(u._id));
  const toggleAll = () => {
    if (allSelected) setSelectedIds(new Set());
    else setSelectedIds(new Set(visible.map(u => u._id)));
  };
  const toggleOne = (id) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id); else next.add(id);
    setSelectedIds(next);
  };
  const toggleBulkRole = (r) => {
    setBulkRoles(prev => prev.includes(r) ? prev.filter(x => x !== r) : [...prev, r]);
  };

  const bulkAssign = async () => {
    if (selectedIds.size === 0 || bulkRoles.length === 0) {
      setBulkMsg("Select at least one user and one role.");
      return;
    }
    setBulkSaving(true); setBulkMsg("");
    try {
      const { data } = await api.post("/admin/users/bulk-role", {
        user_ids: Array.from(selectedIds),
        roles: bulkRoles,
      });
      setBulkMsg(`Assigned ${bulkRoles.join(", ")} to ${data.modified} user(s).`);
      setSelectedIds(new Set());
      fetchUsers();
    } catch (err) {
      setBulkMsg(err.response?.data?.detail || "Bulk assignment failed");
    } finally { setBulkSaving(false); }
  };

  const pendingCount = users.filter(isPending).length;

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

      <div className="space-y-4 max-w-7xl mx-auto">
        {/* Tabs */}
        <div className="flex items-center gap-1 border-b border-[#161A1A]">
          <button
            data-testid="users-tab-all"
            onClick={() => setTab("all")}
            className={`px-4 py-2 text-sm font-semibold transition-all relative ${tab === "all" ? "text-white" : "text-slate-500 hover:text-slate-300"}`}
          >
            <span className="flex items-center gap-2"><UsersIcon size={13} /> All Users <span className="text-[10px] text-slate-500 ml-1">({users.length})</span></span>
            {tab === "all" && <span className="absolute left-0 right-0 -bottom-px h-0.5 bg-teal-400" />}
          </button>
          <button
            data-testid="users-tab-pending"
            onClick={() => setTab("pending")}
            className={`px-4 py-2 text-sm font-semibold transition-all relative ${tab === "pending" ? "text-white" : "text-slate-500 hover:text-slate-300"}`}
          >
            <span className="flex items-center gap-2">
              <UserPlus size={13} /> Pending Approval
              {pendingCount > 0 && <span className="text-[10px] bg-amber-500/15 text-amber-300 border border-amber-500/30 rounded-full px-2 py-0.5 ml-1 font-bold">{pendingCount}</span>}
            </span>
            {tab === "pending" && <span className="absolute left-0 right-0 -bottom-px h-0.5 bg-teal-400" />}
          </button>
        </div>

        <input data-testid="user-search" placeholder="Search users..." value={search} onChange={e => setSearch(e.target.value)}
          className="bg-[#0C0C0C] border border-[#161A1A] rounded-lg text-sm text-white px-4 py-2.5 w-64 focus:outline-none focus:ring-1 focus:ring-teal-500 placeholder-slate-600" />

        {/* Bulk-assign bar (pending tab only) */}
        {tab === "pending" && visible.length > 0 && (
          <div data-testid="bulk-bar" className="bg-[#0C0C0C] border border-teal-500/20 rounded-xl p-4 flex flex-col lg:flex-row lg:items-center gap-3">
            <div className="flex items-center gap-3 flex-shrink-0">
              <span className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Bulk assign</span>
              <span data-testid="bulk-selected-count" className="text-sm text-white font-mono">{selectedIds.size} selected</span>
            </div>
            <div className="flex items-center gap-2 flex-1">
              {ASSIGNABLE_ROLES.map(r => (
                <label key={r} className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid={`bulk-role-${r}`}
                    checked={bulkRoles.includes(r)}
                    onChange={() => toggleBulkRole(r)}
                    className="accent-teal-500 w-3.5 h-3.5"
                  />
                  <span className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase border ${ROLE_BADGE[r]}`}>{ROLE_LABELS[r]}</span>
                </label>
              ))}
            </div>
            <button
              data-testid="bulk-assign-submit"
              onClick={bulkAssign}
              disabled={bulkSaving || selectedIds.size === 0 || bulkRoles.length === 0}
              className="bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold px-4 py-2 rounded-lg flex items-center gap-1.5 disabled:opacity-40 transition-all"
            >
              <Check size={12} weight="bold" /> {bulkSaving ? "Assigning..." : "Apply to selected"}
            </button>
          </div>
        )}
        {bulkMsg && (
          <div data-testid="bulk-msg" className={`text-sm rounded-lg px-3 py-2 ${bulkMsg.startsWith("Assigned") ? "bg-emerald-500/10 text-emerald-300 border border-emerald-500/20" : "bg-red-500/10 text-red-300 border border-red-500/20"}`}>
            {bulkMsg}
          </div>
        )}

        <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="users-table">
              <thead>
                <tr className="border-b border-[#161A1A]">
                  {tab === "pending" && (
                    <th className="text-[10px] font-semibold p-4 text-left w-10">
                      <input
                        type="checkbox"
                        data-testid="bulk-select-all"
                        checked={allSelected}
                        onChange={toggleAll}
                        className="accent-teal-500 w-4 h-4"
                      />
                    </th>
                  )}
                  {["Name", "Email", "Roles", "Status", "Tasks", "Rejected", "Actions"].map(h => (
                    <th key={h} className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-4 text-left">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {loading ? <tr><td colSpan={tab === "pending" ? 8 : 7} className="p-8 text-center text-slate-500">Loading...</td></tr> :
                 visible.length === 0 ? <tr><td colSpan={tab === "pending" ? 8 : 7} className="p-8 text-center text-slate-600">{tab === "pending" ? "No users awaiting approval." : "No users found"}</td></tr> :
                  visible.map((u) => (
                    <tr key={u._id} className="border-b border-[#161A1A]/50 hover:bg-white/[0.02] transition-colors text-sm text-white" data-testid={`user-row-${u._id}`}>
                      {tab === "pending" && (
                        <td className="p-4">
                          <input
                            type="checkbox"
                            data-testid={`bulk-select-${u._id}`}
                            checked={selectedIds.has(u._id)}
                            onChange={() => toggleOne(u._id)}
                            className="accent-teal-500 w-4 h-4"
                          />
                        </td>
                      )}
                      <td className="p-4"><div className="flex items-center gap-2.5"><UserCircle size={18} className="text-slate-500" />{u.name}</div></td>
                      <td className="p-4 text-slate-400 text-xs">{u.email}</td>
                      <td className="p-4"><RoleMultiSelect user={u} onChange={fetchUsers} /></td>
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
