import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { Users, VideoCamera, ListChecks, TrendUp, Clock, CheckCircle } from "@phosphor-icons/react";

function MetricCard({ icon: Icon, label, value, color }) {
  return (
    <div data-testid={`metric-${label.toLowerCase().replace(/\s+/g, '-')}`} className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4 hover:border-[#263535] transition-colors flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs uppercase tracking-[0.1em] text-[#94A3B8]">{label}</span>
        <Icon size={18} className={color} weight="duotone" />
      </div>
      <p className="text-2xl font-bold text-[#F8FAFC]" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>{value}</p>
    </div>
  );
}

export default function AdminDashboard() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/admin/metrics").then(r => setMetrics(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, []);

  if (loading) return (
    <DashboardLayout title="Dashboard">
      <div className="flex items-center justify-center h-64 text-[#94A3B8]">Loading metrics...</div>
    </DashboardLayout>
  );

  const um = metrics?.user_metrics || {};
  const dm = metrics?.dataset_metrics || {};
  const pm = metrics?.productivity || {};

  return (
    <DashboardLayout title="Admin Dashboard">
      <div className="space-y-8">
        <section>
          <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-4 font-medium">User Metrics</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard icon={Users} label="Total Users" value={um.total || 0} color="text-[#5EEAD4]" />
            <MetricCard icon={Users} label="Active Users" value={um.active || 0} color="text-[#10B981]" />
            <MetricCard icon={Users} label="Taskers" value={um.role_distribution?.tasker || 0} color="text-[#FCD34D]" />
            <MetricCard icon={Users} label="Reviewers" value={um.role_distribution?.qr || 0} color="text-[#A5B4FC]" />
          </div>
        </section>

        <section>
          <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-4 font-medium">Dataset Metrics</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <MetricCard icon={VideoCamera} label="Total Videos" value={dm.total_videos || 0} color="text-[#5EEAD4]" />
            <MetricCard icon={CheckCircle} label="Approved" value={dm.approved || 0} color="text-[#10B981]" />
            <MetricCard icon={VideoCamera} label="Rejected" value={dm.rejected || 0} color="text-[#EF4444]" />
            <MetricCard icon={VideoCamera} label="Blacklisted" value={dm.blacklisted || 0} color="text-[#F59E0B]" />
            <MetricCard icon={Clock} label="Pending" value={dm.pending || 0} color="text-[#94A3B8]" />
          </div>
        </section>

        <section>
          <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-4 font-medium">Productivity</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <MetricCard icon={ListChecks} label="Total Tasks" value={pm.total_tasks || 0} color="text-[#5EEAD4]" />
            <MetricCard icon={TrendUp} label="Completed" value={pm.completed || 0} color="text-[#10B981]" />
            <MetricCard icon={Clock} label="Pending" value={pm.pending || 0} color="text-[#F59E0B]" />
          </div>
        </section>
      </div>
    </DashboardLayout>
  );
}
