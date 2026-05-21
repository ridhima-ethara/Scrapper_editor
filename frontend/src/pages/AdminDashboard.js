import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import {
  Users, VideoCamera, ListChecks, TrendUp, Clock, CheckCircle,
  Play, Stop, ArrowsClockwise, Lightning
} from "@phosphor-icons/react";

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
  const [cronLoading, setCronLoading] = useState(false);

  const fetchMetrics = () => {
    api.get("/admin/metrics").then(r => setMetrics(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 15000);
    return () => clearInterval(interval);
  }, []);

  const toggleCron = async (action) => {
    setCronLoading(true);
    try {
      await api.post(`/cron/${action}`);
      fetchMetrics();
    } catch {}
    setCronLoading(false);
  };

  if (loading) return (
    <DashboardLayout title="Dashboard">
      <div className="flex items-center justify-center h-64 text-[#94A3B8]">Loading metrics...</div>
    </DashboardLayout>
  );

  const um = metrics?.user_metrics || {};
  const dm = metrics?.dataset_metrics || {};
  const pm = metrics?.productivity || {};
  const cron = metrics?.cron_status || {};

  return (
    <DashboardLayout title="Admin Dashboard">
      <div className="space-y-8">
        {/* Cron Job Status */}
        <section>
          <h3 className="text-sm uppercase tracking-[0.1em] text-[#94A3B8] mb-4 font-medium">Video Discovery Cron Job</h3>
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-5">
            <div className="flex items-center justify-between flex-wrap gap-4">
              <div className="flex items-center gap-4">
                <div className={`w-3 h-3 rounded-full ${cron.status === "running" ? "bg-[#10B981] animate-pulse" : "bg-[#EF4444]"}`} />
                <span className="text-[#F8FAFC] font-medium">{cron.status === "running" ? "Running" : "Stopped"}</span>
                {cron.status === "running" && cron.current_subcategory && (
                  <span className="text-xs text-[#94A3B8] bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-1">
                    Processing: {cron.current_category}/{cron.current_subcategory}
                  </span>
                )}
              </div>
              <div className="flex gap-2">
                {cron.status !== "running" ? (
                  <button
                    data-testid="start-cron-btn"
                    onClick={() => toggleCron("start")}
                    disabled={cronLoading}
                    className="bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm text-sm px-4 py-2 disabled:opacity-50 flex items-center gap-2"
                  >
                    <Play size={14} /> Start
                  </button>
                ) : (
                  <button
                    data-testid="stop-cron-btn"
                    onClick={() => toggleCron("stop")}
                    disabled={cronLoading}
                    className="bg-[#EF4444] text-white hover:bg-[#DC2626] rounded-sm text-sm px-4 py-2 disabled:opacity-50 flex items-center gap-2"
                  >
                    <Stop size={14} /> Stop
                  </button>
                )}
              </div>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-4">
              <div>
                <p className="text-xs text-[#94A3B8]">Total Discovered</p>
                <p className="text-lg font-bold text-[#5EEAD4]">{cron.total_discovered || 0}</p>
              </div>
              <div>
                <p className="text-xs text-[#94A3B8]">Cycles Completed</p>
                <p className="text-lg font-bold text-[#F8FAFC]">{cron.cycle_count || 0}</p>
              </div>
              <div>
                <p className="text-xs text-[#94A3B8]">Errors</p>
                <p className="text-lg font-bold text-[#EF4444]">{cron.errors || 0}</p>
              </div>
              <div>
                <p className="text-xs text-[#94A3B8]">Last Run</p>
                <p className="text-xs font-mono text-[#94A3B8]">{cron.last_run ? new Date(cron.last_run).toLocaleTimeString() : "N/A"}</p>
              </div>
            </div>
          </div>
        </section>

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
