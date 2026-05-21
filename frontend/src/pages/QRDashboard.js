import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { useNavigate } from "react-router-dom";
import {
  Queue, ShieldCheck, X, ArrowRight, Spinner,
  Users, TrendUp, CheckCircle
} from "@phosphor-icons/react";

function StatCard({ icon: Icon, label, value, color, hint, onClick, testid }) {
  return (
    <button
      onClick={onClick}
      data-testid={testid}
      className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-5 hover:border-teal-500/30 hover:shadow-lg hover:shadow-teal-500/5 transition-all text-left w-full card-glow animate-in cursor-pointer group"
    >
      <div className="flex items-center gap-4">
        <div className={`w-11 h-11 rounded-xl flex items-center justify-center ${color} bg-current/10 group-hover:scale-110 transition-transform`}>
          <Icon size={22} weight="fill" className="text-current" />
        </div>
        <div>
          <p className="text-3xl font-bold text-white">{value}</p>
          <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mt-0.5">{label}</p>
        </div>
      </div>
      {hint && <p className="text-[10px] text-teal-400 mt-3 opacity-0 group-hover:opacity-100 transition-opacity">{hint}</p>}
    </button>
  );
}

function DetailModal({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center backdrop-blur-sm" onClick={onClose}>
      <div className="bg-[#0C0C0C] border border-[#1A2222] rounded-2xl p-6 w-full max-w-2xl mx-4 max-h-[80vh] overflow-y-auto shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-white">{title}</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white transition-colors"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export default function QRDashboard() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState([]);
  const [bypasses, setBypasses] = useState([]);
  const [analytics, setAnalytics] = useState([]);
  const [approved, setApproved] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState(null);

  useEffect(() => {
    Promise.all([
      api.get("/qr/tasks").then(r => setTasks(r.data)).catch(() => {}),
      api.get("/bypass/pending").then(r => setBypasses(r.data)).catch(() => {}),
      api.get("/analytics/taskers").then(r => setAnalytics(r.data)).catch(() => {}),
      api.get("/qr/tasks?status=APPROVED").then(r => setApproved(r.data)).catch(() => {}),
    ]).finally(() => setLoading(false));
  }, []);

  const stats = [
    { key: "queue", label: "Pending Reviews", value: tasks.length, icon: Queue, color: "text-amber-400", hint: "Click to open queue", action: () => navigate("/review-queue") },
    { key: "bypass", label: "Bypass Requests", value: bypasses.length, icon: ShieldCheck, color: "text-teal-400", hint: "Click to triage", action: () => navigate("/bypass-queue") },
    { key: "taskers", label: "Active Taskers", value: analytics.length, icon: Users, color: "text-indigo-400", hint: "Click for breakdown", action: () => setModal("taskers") },
    { key: "approved", label: "Approved (You)", value: approved.length, icon: CheckCircle, color: "text-emerald-400", hint: "Recent approvals", action: () => setModal("approved") },
  ];

  // Quick aggregations for the detail modals
  const topTaskers = [...analytics].sort((a, b) => (b.tasks_completed || 0) - (a.tasks_completed || 0)).slice(0, 10);

  return (
    <DashboardLayout title="QR Dashboard">
      <div className="space-y-6 max-w-7xl mx-auto">
        {/* Hero header — same visual language as Admin */}
        <section className="bg-gradient-to-br from-teal-500/[0.04] via-[#0C0C0C] to-[#0C0C0C] border border-[#161A1A] rounded-2xl p-6 animate-in">
          <div className="flex items-center justify-between flex-wrap gap-4">
            <div>
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Welcome back</p>
              <h2 className="text-2xl font-bold text-white mt-1">Review Centre</h2>
              <p className="text-sm text-slate-400 mt-1">Tasks awaiting your judgment. Click any card below for details.</p>
            </div>
            <button
              data-testid="open-review-queue"
              onClick={() => navigate("/review-queue")}
              className="bg-teal-600 text-white hover:bg-teal-500 rounded-xl text-sm font-semibold px-4 py-2.5 flex items-center gap-2 shadow-lg shadow-teal-500/20 transition-all"
            >
              Open Review Queue <ArrowRight size={14} />
            </button>
          </div>
        </section>

        {loading ? (
          <div className="flex items-center justify-center py-16 text-slate-400"><Spinner size={20} className="animate-spin mr-2" /> Loading metrics...</div>
        ) : (
          <>
            <section>
              <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">At a glance</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger-children">
                {stats.map(s => (
                  <StatCard key={s.key} icon={s.icon} label={s.label} value={s.value} color={s.color} hint={s.hint} onClick={s.action} testid={`qr-stat-${s.key}`} />
                ))}
              </div>
            </section>

            {tasks.length > 0 && (
              <section className="animate-in">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Recent submissions</h3>
                  <button onClick={() => navigate("/review-queue")} className="text-xs text-teal-400 hover:text-teal-300 flex items-center gap-1 font-semibold">
                    View all <ArrowRight size={11} />
                  </button>
                </div>
                <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden card-glow">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-[#161A1A] bg-white/[0.02]">
                        {["Video", "Tasker", "Category", "Submitted", ""].map(h => (
                          <th key={h} className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold p-3 text-left">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {tasks.slice(0, 5).map(t => (
                        <tr
                          key={t.id}
                          data-testid={`qr-recent-${t.id}`}
                          onClick={() => navigate(`/review-queue?task=${t.id}`)}
                          className="border-b border-[#161A1A]/50 hover:bg-white/[0.03] transition-colors text-sm text-white cursor-pointer"
                        >
                          <td className="p-3 max-w-[280px] truncate">{t.title || t.video_id}</td>
                          <td className="p-3 text-slate-400 text-xs">{t.tasker_name || t.tasker_email}</td>
                          <td className="p-3 text-xs"><span className="bg-white/[0.04] rounded-md px-2 py-0.5">{t.category}/{t.subcategory}</span></td>
                          <td className="p-3 text-xs text-slate-500">{t.submitted_at?.split("T")[0] || "—"}</td>
                          <td className="p-3 text-right"><ArrowRight size={12} className="text-slate-500" /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {analytics.length > 0 && (
              <section className="animate-in">
                <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3 flex items-center gap-2">
                  <TrendUp size={12} className="text-teal-400" /> Top performing taskers
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {topTaskers.slice(0, 4).map((t, i) => (
                    <div key={t._id || i} className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-4 flex items-center justify-between card-glow">
                      <div className="min-w-0">
                        <p className="text-sm text-white font-medium truncate">{t.name || t.email}</p>
                        <p className="text-xs text-slate-500 truncate">{t.email}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-2xl font-bold text-teal-400">{t.tasks_completed || 0}</p>
                        <p className="text-[10px] text-slate-500">completed</p>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}

        {/* Modals */}
        {modal === "taskers" && (
          <DetailModal title="Tasker Leaderboard" onClose={() => setModal(null)}>
            {topTaskers.length === 0 ? <p className="text-slate-500 text-sm py-6 text-center">No tasker data yet.</p> : (
              <div className="space-y-2">
                {topTaskers.map((t, i) => (
                  <div key={t._id || i} className="flex items-center justify-between py-3 border-b border-[#151919] last:border-0">
                    <div className="flex items-center gap-3 min-w-0">
                      <span className={`w-7 h-7 rounded-lg flex items-center justify-center text-xs font-bold ${i < 3 ? "bg-teal-500/15 text-teal-300 border border-teal-500/30" : "bg-white/[0.04] text-slate-400"}`}>
                        #{i + 1}
                      </span>
                      <div className="min-w-0">
                        <p className="text-sm text-white font-medium truncate">{t.name || t.email}</p>
                        <p className="text-xs text-slate-500 truncate">{t.email}</p>
                      </div>
                    </div>
                    <div className="text-right flex-shrink-0">
                      <p className="text-base font-bold text-teal-400">{t.tasks_completed || 0}</p>
                      <p className="text-[10px] text-slate-500">done · {t.tasks_rejected || 0} rejected</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </DetailModal>
        )}

        {modal === "approved" && (
          <DetailModal title="Recent Approvals" onClose={() => setModal(null)}>
            {approved.length === 0 ? <p className="text-slate-500 text-sm py-6 text-center">No approvals yet.</p> : (
              <div className="space-y-2">
                {approved.slice(0, 15).map(t => (
                  <div key={t.id} className="bg-[#080808] border border-[#161A1A] rounded-lg p-3">
                    <p className="text-sm text-white font-medium truncate">{t.title || t.video_id}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{t.tasker_name || t.tasker_email} · {t.category}/{t.subcategory}</p>
                    {t.prompt && <p className="text-xs text-slate-400 mt-1.5 line-clamp-2">{t.prompt}</p>}
                  </div>
                ))}
              </div>
            )}
          </DetailModal>
        )}
      </div>
    </DashboardLayout>
  );
}
