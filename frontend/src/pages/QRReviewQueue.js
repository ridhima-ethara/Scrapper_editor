import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { CheckCircle, XCircle, VideoCamera, CaretDown, CaretUp, Spinner, Warning, BookOpen } from "@phosphor-icons/react";

export default function QRReviewQueue() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);
  const [remarks, setRemarks] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [grammarResult, setGrammarResult] = useState(null);
  const [grammarLoading, setGrammarLoading] = useState(false);

  const fetchTasks = () => { setLoading(true); api.get("/qr/tasks").then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false)); };
  useEffect(() => { fetchTasks(); }, []);

  const reviewTask = async (taskId, action) => {
    if ((action === "reject_prompt" || action === "reject_video") && !remarks) { setError("Remarks required for rejection"); return; }
    setActionLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/qr/tasks/${taskId}/review`, { action, remarks });
      setSuccess(`Task ${action.replace(/_/g, " ")} successfully`);
      setExpanded(null); setRemarks(""); setGrammarResult(null);
      fetchTasks();
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setActionLoading(false); }
  };

  const checkGrammar = async (promptText) => {
    setGrammarLoading(true); setGrammarResult(null);
    try {
      const { data } = await api.post("/qr/grammar-check", { prompt: promptText });
      setGrammarResult(data);
    } catch { setGrammarResult({ issues: [], passed: true, error: "Grammar check unavailable" }); }
    finally { setGrammarLoading(false); }
  };

  return (
    <DashboardLayout title="QR Review Queue">
      <div className="space-y-4 max-w-5xl">
        {error && <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-red-300 text-sm animate-in">{error}</div>}
        {success && <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-300 text-sm animate-in">{success}</div>}

        <p className="text-sm text-slate-400">{tasks.length} task(s) pending review</p>

        {loading ? <div className="text-center py-12 text-slate-400">Loading...</div> :
         tasks.length === 0 ? (
          <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-12 text-center">
            <CheckCircle size={32} className="text-slate-600 mx-auto mb-3" />
            <p className="text-slate-500">No tasks pending review</p>
          </div>
        ) : (
          <div className="space-y-3 stagger-children">
            {tasks.map(task => (
              <div key={task.id} data-testid={`qr-task-${task.id}`} className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden card-glow animate-in">
                <button onClick={() => { setExpanded(expanded === task.id ? null : task.id); setRemarks(""); setError(""); setGrammarResult(null); }}
                  className="w-full flex items-center justify-between p-4 hover:bg-white/[0.02] transition-all text-left">
                  <div className="flex items-center gap-4">
                    <div className="w-14 h-9 bg-[#141414] rounded-lg overflow-hidden flex-shrink-0">
                      {task.thumbnail_url ? <img src={task.thumbnail_url} alt="" className="w-full h-full object-cover" /> : <VideoCamera size={18} className="text-slate-600 m-auto mt-2" />}
                    </div>
                    <div>
                      <p className="text-sm text-white font-medium">{task.title || task.video_id}</p>
                      <p className="text-xs text-slate-500">{task.tasker_email} &middot; {task.category}/{task.subcategory}</p>
                    </div>
                  </div>
                  {expanded === task.id ? <CaretUp size={14} className="text-slate-400" /> : <CaretDown size={14} className="text-slate-400" />}
                </button>

                {expanded === task.id && (
                  <div className="border-t border-[#161A1A] p-5 space-y-4 animate-in">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      <div>
                        <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-2">Video Preview</p>
                        <div className="aspect-video bg-black rounded-lg overflow-hidden">
                          <iframe src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(task.trim_start || 0)}`}
                            className="w-full h-full" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowFullScreen title="Review" />
                        </div>
                        <div className="mt-2 flex gap-4 text-[10px] text-slate-500 flex-wrap">
                          <span>Trim: {task.trim_start}s - {task.trim_end}s</span>
                          <span>Duration: {task.trimmed_duration?.toFixed(1)}s</span>
                          <span>Res: {task.resolution}</span>
                          <span>FPS: {task.fps}</span>
                        </div>
                      </div>
                      <div className="space-y-3">
                        <div><p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1">Topic</p><p className="text-sm text-white">{task.topic || "—"}</p></div>
                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Prompt</p>
                            <button data-testid={`grammar-check-${task.id}`} onClick={() => checkGrammar(task.prompt)} disabled={grammarLoading}
                              className="text-[10px] text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-semibold disabled:opacity-50">
                              {grammarLoading ? <Spinner size={10} className="animate-spin" /> : <BookOpen size={10} />} Grammar Check
                            </button>
                          </div>
                          <div className="bg-[#080808] border border-[#1A2222] rounded-lg p-3 text-sm font-mono text-white">{task.prompt || "—"}</div>
                          <p className="text-[10px] text-slate-600 mt-1">{task.prompt ? task.prompt.split(/\s+/).filter(Boolean).length : 0} words</p>
                        </div>
                        {/* Grammar Check Results */}
                        {grammarResult && (
                          <div className={`border rounded-lg p-3 ${grammarResult.passed ? "bg-emerald-500/5 border-emerald-500/20" : "bg-amber-500/5 border-amber-500/20"}`}>
                            <p className={`text-xs font-semibold mb-1 ${grammarResult.passed ? "text-emerald-300" : "text-amber-300"}`}>
                              {grammarResult.passed ? "No grammar issues found" : `${grammarResult.total} issue(s) found`}
                            </p>
                            {grammarResult.issues?.map((issue, i) => (
                              <div key={i} className="text-xs mt-1.5 text-slate-300">
                                <span className="text-amber-400 font-mono text-[10px]">{issue.category}</span>: {issue.message}
                                {issue.replacements?.length > 0 && <span className="text-emerald-400 ml-1">→ {issue.replacements.join(", ")}</span>}
                              </div>
                            ))}
                          </div>
                        )}
                        <div><p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1">Style</p>
                          <span className="bg-white/[0.04] border border-[#1A2222] rounded-md px-2 py-0.5 text-xs text-white">{task.style}</span></div>
                        {task.drive_link && <div><p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1">Drive Link</p>
                          <a href={task.drive_link} target="_blank" rel="noreferrer" className="text-sm text-teal-400 hover:underline">{task.drive_link}</a></div>}
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="border-t border-[#161A1A] pt-4 space-y-3">
                      <div><label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">QR Remarks</label>
                        <textarea data-testid={`qr-remarks-${task.id}`} value={remarks} onChange={e => setRemarks(e.target.value)} rows={2}
                          placeholder="Add remarks (required for rejections)"
                          className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 resize-none focus:outline-none focus:ring-1 focus:ring-teal-500" /></div>
                      <div className="flex gap-3">
                        <button data-testid={`approve-task-${task.id}`} onClick={() => reviewTask(task.id, "approve")} disabled={actionLoading}
                          className="flex-1 bg-teal-600 text-white hover:bg-teal-500 rounded-xl font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all">
                          {actionLoading ? <Spinner size={14} className="animate-spin" /> : <CheckCircle size={14} />} Approve
                        </button>
                        <button data-testid={`reject-prompt-${task.id}`} onClick={() => reviewTask(task.id, "reject_prompt")} disabled={actionLoading}
                          className="flex-1 bg-amber-500/10 border border-amber-500/20 text-amber-300 hover:bg-amber-500/20 rounded-xl font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all">
                          <XCircle size={14} /> Reject Prompt
                        </button>
                        <button data-testid={`reject-video-${task.id}`} onClick={() => reviewTask(task.id, "reject_video")} disabled={actionLoading}
                          className="flex-1 bg-red-500/10 border border-red-500/20 text-red-300 hover:bg-red-500/20 rounded-xl font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all">
                          <XCircle size={14} /> Reject Video
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
