import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { Queue, CheckCircle, ShieldCheck, ChartBar } from "@phosphor-icons/react";

export default function QRDashboard() {
  const [tasks, setTasks] = useState([]);
  const [bypasses, setBypasses] = useState([]);
  const [analytics, setAnalytics] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get("/qr/tasks").then(r => setTasks(r.data)).catch(() => {}),
      api.get("/bypass/pending").then(r => setBypasses(r.data)).catch(() => {}),
      api.get("/analytics/taskers").then(r => setAnalytics(r.data)).catch(() => {}),
    ]).finally(() => setLoading(false));
  }, []);

  const stats = [
    { label: "Pending Reviews", value: tasks.length, icon: Queue, color: "text-[#F59E0B]" },
    { label: "Bypass Requests", value: bypasses.length, icon: ShieldCheck, color: "text-[#5EEAD4]" },
    { label: "Total Taskers", value: analytics.length, icon: ChartBar, color: "text-[#A5B4FC]" },
  ];

  return (
    <DashboardLayout title="QR Dashboard">
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {stats.map(s => (
            <div key={s.label} data-testid={`qr-stat-${s.label.toLowerCase().replace(/\s/g, '-')}`} className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4 flex items-center gap-4">
              <s.icon size={24} className={s.color} weight="duotone" />
              <div>
                <p className="text-2xl font-bold text-[#F8FAFC]">{s.value}</p>
                <p className="text-xs text-[#94A3B8] uppercase tracking-wider">{s.label}</p>
              </div>
            </div>
          ))}
        </div>

        {tasks.length > 0 && (
          <section>
            <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-3 font-medium">Recent Submissions</h3>
            <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-[#1A2222]">
                    <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Video</th>
                    <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Tasker</th>
                    <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Category</th>
                    <th className="text-xs uppercase tracking-wider text-[#94A3B8] font-medium p-3 text-left">Submitted</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.slice(0, 5).map(t => (
                    <tr key={t.id} className="border-b border-[#1A2222]/50 hover:bg-[#141414] transition-colors text-sm text-[#F8FAFC]">
                      <td className="p-3">{t.title || t.video_id}</td>
                      <td className="p-3 text-[#94A3B8]">{t.tasker_email}</td>
                      <td className="p-3">{t.category}/{t.subcategory}</td>
                      <td className="p-3 text-xs text-[#94A3B8]">{t.submitted_at?.split("T")[0]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </DashboardLayout>
  );
}
