import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { formatApiError } from "@/lib/utils";
import { FilmStrip, ListChecks, Clock, CheckCircle, XCircle } from "@phosphor-icons/react";

export default function TaskerDashboard() {
  const { user } = useAuth();
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/tasks/my").then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const inProgress = tasks.filter(t => t.status === "IN_PROGRESS" || t.status === "SBQ_TASK");
  const submitted = tasks.filter(t => t.status === "SUBMITTED");
  const approved = tasks.filter(t => t.status === "APPROVED");
  const rejected = tasks.filter(t => t.status === "REJECTED");

  const stats = [
    { label: "In Progress", value: inProgress.length, icon: Clock, color: "text-[#F59E0B]" },
    { label: "Submitted", value: submitted.length, icon: FilmStrip, color: "text-[#5EEAD4]" },
    { label: "Approved", value: approved.length, icon: CheckCircle, color: "text-[#10B981]" },
    { label: "Rejected", value: rejected.length, icon: XCircle, color: "text-[#EF4444]" },
  ];

  return (
    <DashboardLayout title="Tasker Dashboard">
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {stats.map(s => (
            <div key={s.label} data-testid={`tasker-stat-${s.label.toLowerCase().replace(/\s/g, '-')}`} className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4 flex items-center gap-4">
              <s.icon size={24} className={s.color} weight="duotone" />
              <div>
                <p className="text-2xl font-bold text-[#F8FAFC]">{s.value}</p>
                <p className="text-xs text-[#94A3B8] uppercase tracking-wider">{s.label}</p>
              </div>
            </div>
          ))}
        </div>

        {inProgress.length > 0 && (
          <section>
            <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-3 font-medium">Active Tasks</h3>
            <div className="space-y-2">
              {inProgress.map(t => (
                <a
                  key={t.id}
                  href={`/workspace?task=${t.id}`}
                  data-testid={`task-link-${t.id}`}
                  className="block bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4 hover:border-[#0D9488] transition-all"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-[#F8FAFC] font-medium">{t.title || t.video_id}</p>
                      <p className="text-xs text-[#94A3B8] mt-1">{t.category} / {t.subcategory} &middot; Step: {t.step}</p>
                    </div>
                    <span className={`px-2 py-0.5 rounded-sm text-xs border ${t.status === "SBQ_TASK" ? "bg-[#EF4444]/10 text-[#FCA5A5] border-[#EF4444]/30" : "bg-[#F59E0B]/10 text-[#FCD34D] border-[#F59E0B]/30"}`}>
                      {t.status === "SBQ_TASK" ? "Rework" : t.step}
                    </span>
                  </div>
                  {t.status === "SBQ_TASK" && t.qr_remarks && (
                    <p className="mt-2 text-xs text-[#FCA5A5] bg-[#EF4444]/5 p-2 rounded-sm border border-[#EF4444]/20">
                      QR Feedback: {t.qr_remarks}
                    </p>
                  )}
                </a>
              ))}
            </div>
          </section>
        )}
      </div>
    </DashboardLayout>
  );
}
