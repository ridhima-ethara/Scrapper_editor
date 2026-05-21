import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { ChartBar } from "@phosphor-icons/react";

export default function Analytics() {
  const [analytics, setAnalytics] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/analytics/taskers").then(r => setAnalytics(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, []);

  return (
    <DashboardLayout title="Tasker Performance Analytics">
      <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full" data-testid="analytics-table">
            <thead>
              <tr className="border-b border-[#1A2222]">
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Tasker</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Email</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Assigned</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Submitted</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Prompt Rej.</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Video Rej.</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Approval Rate</th>
                <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-center">Status</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={8} className="p-6 text-center text-[#94A3B8]">Loading analytics...</td></tr>
              ) : analytics.length === 0 ? (
                <tr><td colSpan={8} className="p-6 text-center text-[#475569]">No tasker data available</td></tr>
              ) : (
                analytics.map((a) => (
                  <tr key={a.tasker_id} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]">
                    <td className="p-3 font-medium">{a.name}</td>
                    <td className="p-3 text-[#94A3B8]">{a.email}</td>
                    <td className="p-3 text-center">{a.tasks_assigned}</td>
                    <td className="p-3 text-center">{a.tasks_submitted}</td>
                    <td className="p-3 text-center text-[#FCA5A5]">{a.prompt_rejections}</td>
                    <td className="p-3 text-center text-[#FCA5A5]">{a.video_rejections}</td>
                    <td className="p-3 text-center">
                      <span className={`font-mono ${a.approval_rate >= 80 ? "text-[#10B981]" : a.approval_rate >= 50 ? "text-[#F59E0B]" : "text-[#EF4444]"}`}>
                        {a.approval_rate}%
                      </span>
                    </td>
                    <td className="p-3 text-center">
                      <span className={`px-2 py-0.5 rounded-sm text-xs border ${a.status === "active" ? "bg-[#10B981]/10 text-[#5EEAD4] border-[#10B981]/30" : "bg-[#EF4444]/10 text-[#FCA5A5] border-[#EF4444]/30"}`}>
                        {a.status}
                      </span>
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
