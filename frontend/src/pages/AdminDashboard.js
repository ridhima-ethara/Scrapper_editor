import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import {
  Users, VideoCamera, ListChecks, TrendUp, Clock, CheckCircle,
  Play, Stop, X
} from "@phosphor-icons/react";

function MetricCard({ icon: Icon, label, value, color, onClick, sub }) {
  return (
    <button onClick={onClick} data-testid={`metric-${label.toLowerCase().replace(/\s+/g, '-')}`}
      className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-5 hover:border-teal-500/30 hover:shadow-lg hover:shadow-teal-500/5 transition-all text-left cursor-pointer card-glow animate-in group">
      <div className="flex items-center justify-between mb-3">
        <span className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">{label}</span>
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${color} bg-current/10 group-hover:scale-110 transition-transform`}>
          <Icon size={16} className="text-current" weight="fill" />
        </div>
      </div>
      <p className="text-3xl font-bold text-white">{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </button>
  );
}

function DetailModal({ title, children, onClose }) {
  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center backdrop-blur-sm" onClick={onClose}>
      <div className="bg-[#0C0C0C] border border-[#1A2222] rounded-2xl p-6 w-full max-w-lg mx-4 max-h-[80vh] overflow-y-auto shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-white">{title}</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white transition-colors"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export default function AdminDashboard() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [cronLoading, setCronLoading] = useState(false);
  const [modal, setModal] = useState(null);

  const fetchMetrics = () => {
    api.get("/admin/metrics").then(r => setMetrics(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => { fetchMetrics(); const i = setInterval(fetchMetrics, 15000); return () => clearInterval(i); }, []);

  const toggleCron = async (action) => {
    setCronLoading(true);
    try { await api.post(`/cron/${action}`); fetchMetrics(); } catch (err) { console.error(`cron ${action} failed:`, err); }
    setCronLoading(false);
  };

  if (loading) return <DashboardLayout title="Dashboard"><div className="flex items-center justify-center h-64 text-slate-400">Loading...</div></DashboardLayout>;

  const um = metrics?.user_metrics || {};
  const dm = metrics?.dataset_metrics || {};
  const pm = metrics?.productivity || {};
  const cron = metrics?.cron_status || {};

  return (
    <DashboardLayout title="Admin Dashboard">
      <div className="space-y-6 max-w-7xl mx-auto">
        {/* Cron Job */}
        <section className="animate-in">
          <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Video Discovery Cron Job</h3>
          <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-5">
            <div className="flex items-center justify-between flex-wrap gap-4">
              <div className="flex items-center gap-3">
                <div className={`w-2.5 h-2.5 rounded-full ${cron.status === "running" ? "bg-emerald-400 pulse-dot" : "bg-red-400"}`} />
                <span className="text-white font-semibold text-sm">{cron.status === "running" ? "Running" : "Stopped"}</span>
                {cron.current_subcategory && (
                  <span className="text-xs text-slate-500 bg-white/[0.04] rounded-lg px-3 py-1">{cron.current_category}/{cron.current_subcategory}</span>
                )}
              </div>
              <button data-testid={cron.status === "running" ? "stop-cron-btn" : "start-cron-btn"}
                onClick={() => toggleCron(cron.status === "running" ? "stop" : "start")} disabled={cronLoading}
                className={`text-xs font-semibold px-4 py-2 rounded-lg flex items-center gap-2 transition-all disabled:opacity-50 ${
                  cron.status === "running" ? "bg-red-500/10 text-red-400 hover:bg-red-500/20 border border-red-500/20" : "bg-teal-500/10 text-teal-400 hover:bg-teal-500/20 border border-teal-500/20"
                }`}>
                {cron.status === "running" ? <><Stop size={12} weight="fill" /> Stop</> : <><Play size={12} weight="fill" /> Start</>}
              </button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-4">
              {[
                { l: "Discovered", v: cron.total_discovered || 0, c: "text-teal-400" },
                { l: "Cycles", v: cron.cycle_count || 0, c: "text-white" },
                { l: "Errors", v: cron.errors || 0, c: "text-red-400" },
                { l: "Last Run", v: cron.last_run ? new Date(cron.last_run).toLocaleTimeString() : "—", c: "text-slate-400" }
              ].map(s => (
                <div key={s.l}><p className="text-[10px] uppercase tracking-widest text-slate-600">{s.l}</p><p className={`text-lg font-bold ${s.c}`}>{s.v}</p></div>
              ))}
            </div>
          </div>
        </section>

        {/* User Metrics */}
        <section>
          <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">User Metrics</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger-children">
            <MetricCard icon={Users} label="Total Users" value={um.total || 0} color="text-teal-400" onClick={() => setModal("users")} sub="Click for details" />
            <MetricCard icon={Users} label="Active" value={um.active || 0} color="text-emerald-400" onClick={() => setModal("users")} />
            <MetricCard icon={Users} label="Taskers" value={um.role_distribution?.tasker || 0} color="text-amber-400" onClick={() => setModal("roles")} />
            <MetricCard icon={Users} label="Reviewers" value={um.role_distribution?.qr || 0} color="text-indigo-400" onClick={() => setModal("roles")} />
          </div>
        </section>

        {/* Dataset Metrics */}
        <section>
          <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Dataset Metrics</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 stagger-children">
            <MetricCard icon={VideoCamera} label="Total Videos" value={dm.total_videos || 0} color="text-teal-400" onClick={() => setModal("videos")} sub="All discovered" />
            <MetricCard icon={CheckCircle} label="Approved" value={dm.approved || 0} color="text-emerald-400" onClick={() => setModal("approved")} />
            <MetricCard icon={VideoCamera} label="Rejected" value={dm.rejected || 0} color="text-red-400" onClick={() => setModal("rejected")} />
            <MetricCard icon={VideoCamera} label="Blacklisted" value={dm.blacklisted || 0} color="text-amber-400" onClick={() => setModal("blacklisted")} />
            <MetricCard icon={Clock} label="Pending" value={dm.pending || 0} color="text-slate-400" onClick={() => setModal("pending")} />
          </div>
        </section>

        {/* Productivity */}
        <section>
          <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Productivity</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 stagger-children">
            <MetricCard icon={ListChecks} label="Total Tasks" value={pm.total_tasks || 0} color="text-teal-400" onClick={() => setModal("tasks")} sub="All assigned tasks" />
            <MetricCard icon={TrendUp} label="Completed" value={pm.completed || 0} color="text-emerald-400" onClick={() => setModal("completed")} />
            <MetricCard icon={Clock} label="Pending" value={pm.pending || 0} color="text-amber-400" onClick={() => setModal("pending_tasks")} />
          </div>
        </section>

        {/* Modal for detail popups */}
        {modal && (
          <DetailModal title={`${modal.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase())} Details`} onClose={() => setModal(null)}>
            <MetricDetail type={modal} um={um} dm={dm} pm={pm} />
          </DetailModal>
        )}
      </div>
    </DashboardLayout>
  );
}

function MetricDetail({ type, um, dm, pm }) {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        if (type === "users" || type === "roles") {
          const r = await api.get("/admin/users");
          setData(r.data);
        } else if (type === "videos" || type === "approved" || type === "rejected" || type === "pending") {
          const status = type === "approved" ? "APPROVED" : type === "rejected" ? "REJECTED" : type === "pending" ? "NEW" : "";
          const r = await api.get(`/videos/candidates?status=${status}&limit=10`);
          setData(r.data.videos || []);
        } else if (type === "tasks" || type === "completed" || type === "pending_tasks") {
          const status = type === "completed" ? "APPROVED" : type === "pending_tasks" ? "SUBMITTED" : "";
          const r = await api.get(`/admin/submissions?status=${status || "APPROVED"}`);
          setData(Array.isArray(r.data) ? r.data : []);
        } else if (type === "blacklisted") {
          const r = await api.get("/admin/submissions?status=BLACKLISTED");
          setData(Array.isArray(r.data) ? r.data : []);
        }
      } catch { setData([]); }
      setLoading(false);
    };
    fetchData();
  }, [type]);

  if (loading) return <p className="text-slate-400 text-sm">Loading...</p>;
  if (data.length === 0) return <p className="text-slate-500 text-sm">No data available</p>;

  if (type === "users" || type === "roles") {
    return (
      <div className="space-y-2">
        {data.slice(0, 10).map((u, i) => (
          <div key={u._id || u.email || `user-${i}`} className="flex items-center justify-between py-2 border-b border-[#151919] last:border-0">
            <div>
              <p className="text-sm text-white font-medium">{u.name}</p>
              <p className="text-xs text-slate-500">{u.email}</p>
            </div>
            <span className="text-xs px-2 py-1 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/20">{u.role}</span>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {data.slice(0, 10).map((item, i) => (
        <div key={item.id || item.video_id || `item-${i}`} className="py-2 border-b border-[#151919] last:border-0">
          <p className="text-sm text-white">{item.title || item.video_id || item.id?.slice(0, 12) || "Item"}</p>
          <p className="text-xs text-slate-500">{item.category ? `${item.category}/${item.subcategory}` : item.reason || ""}</p>
        </div>
      ))}
    </div>
  );
}
