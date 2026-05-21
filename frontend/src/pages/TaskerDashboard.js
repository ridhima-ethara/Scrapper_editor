import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { FilmStrip, ListChecks, Clock, CheckCircle, XCircle, X, ArrowRight, Warning } from "@phosphor-icons/react";

function StatCard({ icon: Icon, label, value, color, onClick, items }) {
  return (
    <button onClick={onClick} className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-5 hover:border-teal-500/30 hover:shadow-lg hover:shadow-teal-500/5 transition-all text-left w-full card-glow animate-in cursor-pointer group">
      <div className="flex items-center gap-4">
        <div className={`w-11 h-11 rounded-xl flex items-center justify-center ${color} bg-current/10 group-hover:scale-110 transition-transform`}>
          <Icon size={22} weight="fill" className="text-current" />
        </div>
        <div>
          <p className="text-3xl font-bold text-white">{value}</p>
          <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mt-0.5">{label}</p>
        </div>
      </div>
      {items > 0 && <p className="text-[10px] text-teal-400 mt-3">Click to view details</p>}
    </button>
  );
}

function DetailModal({ title, tasks, onClose, onContinue }) {
  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center backdrop-blur-sm" onClick={onClose}>
      <div className="bg-[#0C0C0C] border border-[#1A2222] rounded-2xl p-6 w-full max-w-2xl mx-4 max-h-[80vh] overflow-y-auto shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-bold text-white">{title}</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white transition-colors"><X size={18} /></button>
        </div>
        {tasks.length === 0 ? <p className="text-slate-500 text-sm py-8 text-center">No tasks in this category</p> : (
          <div className="space-y-2">
            {tasks.map(t => (
              <div key={t.id} className="bg-[#080808] border border-[#161A1A] rounded-xl p-4 hover:border-teal-500/20 transition-all">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-white font-medium truncate">{t.title || t.video_id}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{t.category} / {t.subcategory}</p>
                    <div className="flex items-center gap-3 mt-2 flex-wrap">
                      <span className="text-[10px] font-mono text-slate-500">Step: {t.step}</span>
                      {t.trimmed_duration && <span className="text-[10px] font-mono text-slate-500">Trim: {t.trimmed_duration?.toFixed(1)}s</span>}
                      {t.drive_link && <a href={t.drive_link} target="_blank" rel="noreferrer" className="text-[10px] text-teal-400 hover:underline">Drive</a>}
                    </div>
                    {t.qr_remarks && (
                      <div className="mt-2 flex items-start gap-1.5">
                        <Warning size={12} className="text-red-400 mt-0.5 flex-shrink-0" />
                        <p className="text-xs text-red-300">{t.qr_remarks}</p>
                      </div>
                    )}
                    {t.prompt && <p className="text-xs text-slate-400 mt-2 line-clamp-2">{t.prompt}</p>}
                  </div>
                  {(t.status === "IN_PROGRESS" || t.status === "SBQ_TASK") && (
                    <a href={`/workspace?task=${t.id}`} onClick={e => { e.stopPropagation(); onClose(); }}
                      className="flex-shrink-0 bg-teal-600 text-white rounded-lg text-xs font-semibold px-3 py-1.5 hover:bg-teal-500 transition-all flex items-center gap-1">
                      Continue <ArrowRight size={10} />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function TaskerDashboard() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState(null);

  useEffect(() => {
    api.get("/tasks/my").then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const inProgress = tasks.filter(t => t.status === "IN_PROGRESS" || t.status === "SBQ_TASK");
  const submitted = tasks.filter(t => t.status === "SUBMITTED");
  const approved = tasks.filter(t => t.status === "APPROVED");
  const rejected = tasks.filter(t => ["REJECTED", "REJECTED_BY_TASKER"].includes(t.status));

  const stats = [
    { key: "progress", label: "In Progress", value: inProgress.length, icon: Clock, color: "text-amber-400", items: inProgress },
    { key: "submitted", label: "Submitted", value: submitted.length, icon: FilmStrip, color: "text-teal-400", items: submitted },
    { key: "approved", label: "Approved", value: approved.length, icon: CheckCircle, color: "text-emerald-400", items: approved },
    { key: "rejected", label: "Rejected", value: rejected.length, icon: XCircle, color: "text-red-400", items: rejected },
  ];

  return (
    <DashboardLayout title="Tasker Dashboard">
      <div className="space-y-6 max-w-7xl mx-auto">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger-children">
          {stats.map(s => (
            <StatCard key={s.key} icon={s.icon} label={s.label} value={s.value} color={s.color}
              onClick={() => setModal(s.key)} items={s.items.length} />
          ))}
        </div>

        {inProgress.length > 0 && (
          <section className="animate-in">
            <h3 className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Active Tasks</h3>
            <div className="space-y-2">
              {inProgress.map(t => (
                <a key={t.id} href={`/workspace?task=${t.id}`} data-testid={`task-link-${t.id}`}
                  className="block bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-4 hover:border-teal-500/30 hover:shadow-lg hover:shadow-teal-500/5 transition-all card-glow">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-white font-medium">{t.title || t.video_id}</p>
                      <p className="text-xs text-slate-500 mt-0.5">{t.category} / {t.subcategory} &middot; Step: {t.step}</p>
                    </div>
                    <span className={`px-2.5 py-1 rounded-lg text-[10px] font-semibold border ${t.status === "SBQ_TASK" ? "bg-red-500/10 text-red-300 border-red-500/20" : "bg-amber-500/10 text-amber-300 border-amber-500/20"}`}>
                      {t.status === "SBQ_TASK" ? "Rework" : t.step}
                    </span>
                  </div>
                  {t.status === "SBQ_TASK" && t.qr_remarks && (
                    <p className="mt-2 text-xs text-red-300 bg-red-500/5 p-2 rounded-lg border border-red-500/10">QR: {t.qr_remarks}</p>
                  )}
                </a>
              ))}
            </div>
          </section>
        )}

        {modal && (
          <DetailModal
            title={stats.find(s => s.key === modal)?.label || "Tasks"}
            tasks={stats.find(s => s.key === modal)?.items || []}
            onClose={() => setModal(null)}
          />
        )}
      </div>
    </DashboardLayout>
  );
}
