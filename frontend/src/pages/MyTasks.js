import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { ListChecks, CheckCircle, XCircle, Clock } from "@phosphor-icons/react";

export default function MyTasks() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    const url = filter ? `/tasks/my?status=${filter}` : "/tasks/my";
    api.get(url).then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, [filter]);

  const statusBadge = (status) => ({
    IN_PROGRESS: "bg-[#F59E0B]/10 text-[#FCD34D] border-[#F59E0B]/30",
    SUBMITTED: "bg-[#0D9488]/10 text-[#5EEAD4] border-[#0D9488]/30",
    APPROVED: "bg-[#10B981]/10 text-[#5EEAD4] border-[#10B981]/30",
    REJECTED: "bg-[#EF4444]/10 text-[#FCA5A5] border-[#EF4444]/30",
    SBQ_TASK: "bg-[#EF4444]/10 text-[#FCA5A5] border-[#EF4444]/30",
  }[status] || "bg-[#94A3B8]/10 text-[#94A3B8] border-[#94A3B8]/30");

  return (
    <DashboardLayout title="My Tasks">
      <div className="space-y-4">
        <div className="flex gap-2">
          {["", "IN_PROGRESS", "SUBMITTED", "APPROVED", "REJECTED", "SBQ_TASK"].map(f => (
            <button
              key={f}
              data-testid={`filter-${f || 'all'}`}
              onClick={() => { setFilter(f); setLoading(true); }}
              className={`px-3 py-1.5 rounded-sm text-xs font-medium border transition-colors ${filter === f ? "bg-[#141414] border-[#263535] text-[#F8FAFC]" : "border-[#1A2222] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
            >
              {f || "All"}
            </button>
          ))}
        </div>

        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="my-tasks-table">
              <thead>
                <tr className="border-b border-[#1A2222]">
                  <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Video</th>
                  <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Category</th>
                  <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Step</th>
                  <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Status</th>
                  <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Actions</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={5} className="p-6 text-center text-[#94A3B8]">Loading...</td></tr>
                ) : tasks.length === 0 ? (
                  <tr><td colSpan={5} className="p-6 text-center text-[#475569]">No tasks found</td></tr>
                ) : (
                  tasks.map(t => (
                    <tr key={t.id} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]">
                      <td className="p-3">{t.title || t.video_id}</td>
                      <td className="p-3 text-[#94A3B8]">{t.category}/{t.subcategory}</td>
                      <td className="p-3 font-mono text-xs text-[#94A3B8]">{t.step}</td>
                      <td className="p-3">
                        <span className={`px-2 py-0.5 rounded-sm text-xs border ${statusBadge(t.status)}`}>
                          {t.status}
                        </span>
                      </td>
                      <td className="p-3">
                        {(t.status === "IN_PROGRESS" || t.status === "SBQ_TASK") && (
                          <a href={`/workspace?task=${t.id}`} className="text-[#5EEAD4] hover:underline text-xs">Continue</a>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
