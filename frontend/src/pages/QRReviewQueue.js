import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { buildBackendUrl } from "@/lib/backend";
import { formatApiError } from "@/lib/utils";
import {
  CheckCircle, XCircle, VideoCamera, CaretDown, CaretUp, Spinner,
  BookOpen, PencilSimple, MagnifyingGlass, X, ArrowsClockwise, ChatCircle
} from "@phosphor-icons/react";

const STYLES = ["Exhaustive", "Precise", "Casual", "Narrative", "Creative", "Terse"];

// Action labels exposed to QRs. The backend keys remain stable; only the UI
// labels changed per product requirement.
const ACTION_LABELS = {
  approve:        "Approve",
  send_to_self:   "Send to Self",
  reject_prompt:  "Prompt Issue · SBQ to Tasker",
  reject_video:   "Reject Task",
};

export default function QRReviewQueue() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);
  const [remarks, setRemarks] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [grammarResult, setGrammarResult] = useState(null);
  const [grammarLoading, setGrammarLoading] = useState(false);
  const [search, setSearch] = useState("");

  // Per-task edit state. Initialised when the row expands.
  const [editPrompt, setEditPrompt] = useState("");
  const [editTopic, setEditTopic] = useState("");
  const [editStyle, setEditStyle] = useState("Precise");

  const fetchTasks = (q = "") => {
    setLoading(true);
    const url = q ? `/qr/tasks?q=${encodeURIComponent(q)}` : "/qr/tasks";
    api.get(url).then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => { fetchTasks(); }, []);

  // Debounced server-side search by tasker name / email.
  useEffect(() => {
    const handle = setTimeout(() => fetchTasks(search), 300);
    return () => clearTimeout(handle);
  }, [search]);

  const openTask = (task) => {
    const next = expanded === task.id ? null : task.id;
    setExpanded(next);
    setRemarks(""); setError(""); setGrammarResult(null);
    if (next) {
      setEditPrompt(task.prompt || "");
      setEditTopic(task.topic || "");
      setEditStyle(task.style || "Precise");
    }
  };

  const reviewTask = async (task, action) => {
    // Only approve + send_to_self can run without remarks; the two rejection
    // actions still require a reason.
    if ((action === "reject_prompt" || action === "reject_video") && !remarks) {
      setError("Remarks required for rejection");
      return;
    }
    setActionLoading(true); setError(""); setSuccess("");

    const payload = { action, remarks };
    if (action === "approve") {
      // Send edits only when they differ from the stored values, so a plain
      // approval keeps the task untouched.
      if (editPrompt !== (task.prompt || "")) payload.prompt = editPrompt;
      if (editTopic !== (task.topic || "")) payload.topic = editTopic;
      if (editStyle !== (task.style || "Precise")) payload.style = editStyle;
    }

    try {
      const { data } = await api.post(`/qr/tasks/${task.id}/review`, payload);
      const editsMsg = data.edits_applied?.length ? ` (edits: ${data.edits_applied.join(", ")})` : "";
      setSuccess(`${ACTION_LABELS[action] || action}${editsMsg}`);
      setExpanded(null); setRemarks(""); setGrammarResult(null);
      if (action === "send_to_self" && data.link) {
        // Bounce the QR straight into the tasker workspace on the picked-up task.
        navigate(data.link);
        return;
      }
      fetchTasks(search);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally {
      setActionLoading(false);
    }
  };

  const checkGrammar = async (text) => {
    setGrammarLoading(true); setGrammarResult(null);
    try {
      const { data } = await api.post("/qr/grammar-check", { prompt: text });
      setGrammarResult(data);
    } catch {
      setGrammarResult({ issues: [], passed: true, error: "Grammar check unavailable" });
    } finally {
      setGrammarLoading(false);
    }
  };

  const hasEdits = (task) =>
    expanded === task.id && (
      editPrompt !== (task.prompt || "") ||
      editTopic !== (task.topic || "") ||
      editStyle !== (task.style || "Precise")
    );

  return (
    <DashboardLayout title="QR Review Queue">
      <div className="space-y-4 max-w-7xl mx-auto">
        {/* Search by tasker name / email */}
        <div className="relative">
          <MagnifyingGlass size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            data-testid="qr-tasker-search"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by tasker name or email..."
            className="bg-[#0C0C0C] border border-[#161A1A] rounded-lg text-sm text-white pl-10 pr-9 py-2.5 w-full md:w-96 focus:outline-none focus:ring-1 focus:ring-teal-500 placeholder-slate-600"
          />
          {search && (
            <button
              data-testid="qr-tasker-search-clear"
              onClick={() => setSearch("")}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white"
            >
              <X size={12} />
            </button>
          )}
        </div>

        {error && <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-red-300 text-sm animate-in">{error}</div>}
        {success && <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-300 text-sm animate-in">{success}</div>}

        <p className="text-sm text-slate-400">{tasks.length} task(s){search ? ` matching “${search}”` : ""}</p>

        {loading ? <div className="text-center py-12 text-slate-400">Loading...</div> :
         tasks.length === 0 ? (
          <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-12 text-center">
            <CheckCircle size={32} className="text-slate-600 mx-auto mb-3" />
            <p className="text-slate-500">{search ? "No tasks match this tasker." : "No tasks pending review"}</p>
          </div>
        ) : (
          <div className="space-y-3 stagger-children">
            {tasks.map(task => (
              <div key={task.id} data-testid={`qr-task-${task.id}`} className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl overflow-hidden card-glow animate-in">
                <button onClick={() => openTask(task)} className="w-full flex items-center justify-between p-4 hover:bg-white/[0.02] transition-all text-left">
                  <div className="flex items-center gap-4">
                    <div className="w-14 h-9 bg-[#141414] rounded-lg overflow-hidden flex-shrink-0">
                      {task.thumbnail_url ? <img src={task.thumbnail_url} alt="" className="w-full h-full object-cover" /> : <VideoCamera size={18} className="text-slate-600 m-auto mt-2" />}
                    </div>
                    <div>
                      <p className="text-sm text-white font-medium">{task.title || task.video_id}</p>
                      <p className="text-xs text-slate-500">
                        {task.tasker_name ? `${task.tasker_name} · ` : ""}{task.tasker_email} &middot; {task.category}/{task.subcategory}
                      </p>
                    </div>
                  </div>
                  {expanded === task.id ? <CaretUp size={14} className="text-slate-400" /> : <CaretDown size={14} className="text-slate-400" />}
                </button>

                {expanded === task.id && (
                  <div className="border-t border-[#161A1A] p-5 space-y-4 animate-in">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      <div>
                        <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-2">Trimmed Clip</p>
                        <div className="aspect-video bg-black rounded-lg overflow-hidden">
                          {task.trimmed_path ? (
                            <video
                              data-testid={`qr-trim-player-${task.id}`}
                              controls
                              preload="metadata"
                              className="w-full h-full object-contain bg-black"
                              src={buildBackendUrl(`/api/tasks/${task.id}/video?v=${encodeURIComponent(task.trimmed_path || task.id)}`)}
                            />
                          ) : (
                            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
                              No cached clip on disk for this task.
                            </div>
                          )}
                        </div>
                        <div className="mt-2 flex gap-4 text-[10px] text-slate-500 flex-wrap">
                          <span>Trim: {task.trim_start}s - {task.trim_end}s</span>
                          <span>Duration: {task.trimmed_duration?.toFixed(1)}s</span>
                          <span>Res: {task.resolution}</span>
                          <span>FPS: {task.fps}</span>
                          {task.audio_sample_rate ? <span className={task.audio_sample_rate === 48000 ? "text-emerald-400" : "text-red-400"}>Audio: {(task.audio_sample_rate / 1000).toFixed(1)} kHz</span> : null}
                        </div>
                      </div>
                      <div className="space-y-3">
                        <div className="flex items-center gap-1.5 text-[10px] text-amber-400">
                          <PencilSimple size={10} /> Inline edit — your changes save when you Approve.
                        </div>

                        <div>
                          <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Topic</label>
                          <input
                            data-testid={`qr-edit-topic-${task.id}`}
                            value={editTopic}
                            onChange={e => setEditTopic(e.target.value)}
                            className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 focus:outline-none focus:ring-1 focus:ring-teal-500"
                          />
                        </div>

                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Prompt</label>
                            <button data-testid={`grammar-check-${task.id}`} onClick={() => checkGrammar(editPrompt)} disabled={grammarLoading}
                              className="text-[10px] text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-semibold disabled:opacity-50">
                              {grammarLoading ? <Spinner size={10} className="animate-spin" /> : <BookOpen size={10} />} Grammar Check
                            </button>
                          </div>
                          <textarea
                            data-testid={`qr-edit-prompt-${task.id}`}
                            value={editPrompt}
                            onChange={e => setEditPrompt(e.target.value)}
                            rows={5}
                            className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm font-mono text-white p-3 focus:outline-none focus:ring-1 focus:ring-teal-500 resize-none"
                          />
                          <p className="text-[10px] text-slate-600 mt-1">{editPrompt ? editPrompt.split(/\s+/).filter(Boolean).length : 0} words</p>
                        </div>

                        {grammarResult && (
                          <div className={`border rounded-lg p-3 ${grammarResult.passed ? "bg-emerald-500/5 border-emerald-500/20" : "bg-amber-500/5 border-amber-500/20"}`}>
                            <p className={`text-xs font-semibold mb-1 ${grammarResult.passed ? "text-emerald-300" : "text-amber-300"}`}>
                              {grammarResult.passed ? "No grammar issues found" : `${grammarResult.total} issue(s) found`}
                            </p>
                            {grammarResult.issues?.map((issue, i) => (
                              <div key={i} className="text-xs mt-1.5 text-slate-300">
                                <span className="text-amber-400 font-mono text-[10px]">{issue.type || issue.category}</span>: {issue.message}
                                {issue.replacements?.length > 0 && <span className="text-emerald-400 ml-1">→ {issue.replacements.join(", ")}</span>}
                              </div>
                            ))}
                          </div>
                        )}

                        <div>
                          <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Style</label>
                          <select
                            data-testid={`qr-edit-style-${task.id}`}
                            value={editStyle}
                            onChange={e => setEditStyle(e.target.value)}
                            className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 focus:outline-none focus:ring-1 focus:ring-teal-500"
                          >
                            {STYLES.map(s => <option key={s} value={s}>{s}</option>)}
                          </select>
                        </div>

                        {(task.youtube_url || task.video_id) && (
                          <div>
                            <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1">YouTube source</p>
                            <a
                              data-testid={`qr-youtube-link-${task.id}`}
                              href={task.youtube_url || `https://www.youtube.com/watch?v=${task.video_id}`}
                              target="_blank"
                              rel="noreferrer"
                              className="text-sm text-teal-400 hover:underline break-all"
                            >
                              {task.youtube_url || `https://www.youtube.com/watch?v=${task.video_id}`}
                            </a>
                          </div>
                        )}
                        {task.drive_link && (
                          <p className="text-[10px] text-slate-600 truncate">
                            Drive copy:{" "}
                            <a href={task.drive_link} target="_blank" rel="noreferrer" className="text-slate-400 hover:text-teal-400 underline-offset-2 hover:underline">
                              open in Drive
                            </a>
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="border-t border-[#161A1A] pt-4 space-y-3">
                      <div>
                        <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">QR Remarks</label>
                        <textarea data-testid={`qr-remarks-${task.id}`} value={remarks} onChange={e => setRemarks(e.target.value)} rows={2}
                          placeholder="Add remarks (required for rejections)"
                          className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 resize-none focus:outline-none focus:ring-1 focus:ring-teal-500" />
                      </div>
                      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
                        <button data-testid={`approve-task-${task.id}`} onClick={() => reviewTask(task, "approve")} disabled={actionLoading}
                          className="bg-teal-600 text-white hover:bg-teal-500 rounded-xl font-semibold text-xs px-3 py-2.5 disabled:opacity-40 flex items-center justify-center gap-1.5 transition-all">
                          {actionLoading ? <Spinner size={12} className="animate-spin" /> : <CheckCircle size={12} weight="fill" />}
                          {hasEdits(task) ? "Save & Approve" : ACTION_LABELS.approve}
                        </button>
                        <button data-testid={`send-to-self-${task.id}`} onClick={() => reviewTask(task, "send_to_self")} disabled={actionLoading}
                          className="bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 hover:bg-indigo-500/20 rounded-xl font-semibold text-xs px-3 py-2.5 disabled:opacity-40 flex items-center justify-center gap-1.5 transition-all">
                          <ArrowsClockwise size={12} weight="fill" /> {ACTION_LABELS.send_to_self}
                        </button>
                        <button data-testid={`reject-prompt-${task.id}`} onClick={() => reviewTask(task, "reject_prompt")} disabled={actionLoading}
                          className="bg-amber-500/10 border border-amber-500/30 text-amber-300 hover:bg-amber-500/20 rounded-xl font-semibold text-xs px-3 py-2.5 disabled:opacity-40 flex items-center justify-center gap-1.5 transition-all">
                          <ChatCircle size={12} weight="fill" /> {ACTION_LABELS.reject_prompt}
                        </button>
                        <button data-testid={`reject-video-${task.id}`} onClick={() => reviewTask(task, "reject_video")} disabled={actionLoading}
                          className="bg-red-500/10 border border-red-500/30 text-red-300 hover:bg-red-500/20 rounded-xl font-semibold text-xs px-3 py-2.5 disabled:opacity-40 flex items-center justify-center gap-1.5 transition-all">
                          <XCircle size={12} weight="fill" /> {ACTION_LABELS.reject_video}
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
