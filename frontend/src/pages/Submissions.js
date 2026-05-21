import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { CheckCircle, XCircle, Prohibit } from "@phosphor-icons/react";

export default function Submissions() {
  const [tab, setTab] = useState("APPROVED");
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.get(`/admin/submissions?status=${tab}`).then(r => setItems(r.data)).catch(() => setItems([])).finally(() => setLoading(false));
  }, [tab]);

  const tabs = [
    { key: "APPROVED", label: "Approved", icon: CheckCircle, color: "text-[#10B981]" },
    { key: "REJECTED", label: "Rejected", icon: XCircle, color: "text-[#EF4444]" },
    { key: "BLACKLISTED", label: "Blacklisted", icon: Prohibit, color: "text-[#F59E0B]" },
  ];

  return (
    <DashboardLayout title="Submissions">
      <div className="space-y-4">
        <div className="flex gap-2">
          {tabs.map(t => (
            <button
              key={t.key}
              data-testid={`tab-${t.key.toLowerCase()}`}
              onClick={() => setTab(t.key)}
              className={`flex items-center gap-2 px-4 py-2 rounded-sm text-sm font-medium transition-colors border ${tab === t.key ? "bg-[#141414] border-[#263535] text-[#F8FAFC]" : "border-[#1A2222] text-[#94A3B8] hover:text-[#F8FAFC]"}`}
            >
              <t.icon size={16} className={t.color} />
              {t.label}
            </button>
          ))}
        </div>

        <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="submissions-table">
              <thead>
                <tr className="border-b border-[#1A2222]">
                  {tab === "BLACKLISTED" ? (
                    <>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Video</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Reason</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Rejected By</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Date</th>
                    </>
                  ) : (
                    <>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Task ID</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Video</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Tasker</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Category</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Prompt</th>
                      <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">QR Remarks</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={6} className="p-6 text-center text-[#94A3B8]">Loading...</td></tr>
                ) : items.length === 0 ? (
                  <tr><td colSpan={6} className="p-6 text-center text-[#475569]">No items found</td></tr>
                ) : (
                  items.map((item, i) => (
                    <tr key={i} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]">
                      {tab === "BLACKLISTED" ? (
                        <>
                          <td className="p-3">{item.title || item.video_id}</td>
                          <td className="p-3 text-[#FCA5A5]">{item.reason}</td>
                          <td className="p-3 text-[#94A3B8]">{item.rejected_by}</td>
                          <td className="p-3 text-[#94A3B8]">{item.rejected_at?.split("T")[0]}</td>
                        </>
                      ) : (
                        <>
                          <td className="p-3 font-mono text-xs text-[#94A3B8]">{item.id?.slice(0, 8)}</td>
                          <td className="p-3">{item.title || item.video_id}</td>
                          <td className="p-3 text-[#94A3B8]">{item.tasker_email}</td>
                          <td className="p-3">{item.category}/{item.subcategory}</td>
                          <td className="p-3 max-w-xs truncate text-[#94A3B8]">{item.prompt}</td>
                          <td className="p-3 text-[#94A3B8]">{item.qr_remarks || "-"}</td>
                        </>
                      )}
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
