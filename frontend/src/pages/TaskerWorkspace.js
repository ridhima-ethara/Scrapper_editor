import React, { useEffect, useState, useCallback } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import { useSearchParams, useNavigate } from "react-router-dom";
import {
  Play, Pause, SkipBack, SkipForward, Scissors, PaperPlaneRight, CheckCircle,
  XCircle, Warning, ArrowRight, Spinner, MagnifyingGlass
} from "@phosphor-icons/react";

const REJECT_REASONS = [
  "Wrong Category", "Advertisement", "Watermark", "Copyright", "Not English",
  "Celebrity", "Poor Quality", "Multiple Cuts", "Other"
];

const STYLES = ["Exhaustive", "Precise", "Casual", "Narrative", "Creative", "Terse"];

export default function TaskerWorkspace() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const taskId = searchParams.get("task");

  const [task, setTask] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Task assignment
  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [description, setDescription] = useState("");
  const [categoriesData, setCategoriesData] = useState([]);

  // Reject dialog
  const [showReject, setShowReject] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectComment, setRejectComment] = useState("");

  // Trim
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(10);

  // Metadata
  const [topic, setTopic] = useState("");
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("Precise");

  // Linter
  const [linterResult, setLinterResult] = useState(null);
  const [lintLoading, setLintLoading] = useState(false);

  // Bypass
  const [showBypass, setShowBypass] = useState(false);
  const [bypassReason, setBypassReason] = useState("");
  const [bypassComments, setBypassComments] = useState("");

  const loadTask = useCallback(async (id) => {
    try {
      const { data } = await api.get(`/tasks/${id}`);
      setTask(data);
      setTrimStart(data.trim_start || 0);
      setTrimEnd(data.trim_end || Math.min(data.duration || 10, 15));
      setTopic(data.topic || "");
      setPrompt(data.prompt || "");
      setStyle(data.style || "Precise");
      setLinterResult(data.linter_result || null);
    } catch (err) {
      setError("Failed to load task");
    }
  }, []);

  useEffect(() => {
    if (taskId) loadTask(taskId);
    else {
      api.get("/videos/categories").then(r => setCategoriesData(r.data)).catch(() => {});
    }
  }, [taskId, loadTask]);

  const assignTask = async (e) => {
    e.preventDefault();
    setLoading(true); setError(""); setSuccess("");
    try {
      const { data } = await api.post("/tasks/assign", { category, subcategory, description });
      navigate(`/workspace?task=${data.id}`);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  const reviewVideo = async (action) => {
    setLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/tasks/${task.id}/review`, { action, reject_reason: rejectReason, reject_comment: rejectComment });
      if (action === "approve") {
        setSuccess("Video approved! Proceed to trimming.");
        loadTask(task.id);
      } else {
        setSuccess("Video rejected.");
        setTimeout(() => navigate("/"), 1500);
      }
      setShowReject(false);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  const saveTrim = async () => {
    setLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/tasks/${task.id}/trim`, { trim_start: trimStart, trim_end: trimEnd });
      setSuccess("Trim saved!");
      loadTask(task.id);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  const saveMetadata = async () => {
    setLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/tasks/${task.id}/metadata`, { topic, prompt, style, resolution: task.resolution || "1920x1080", fps: String(task.fps || "30") });
      setSuccess("Metadata saved!");
      loadTask(task.id);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  const runLinter = async () => {
    setLintLoading(true); setError("");
    try {
      const { data } = await api.post(`/tasks/${task.id}/lint`, { prompt });
      setLinterResult(data);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLintLoading(false); }
  };

  const requestBypass = async () => {
    setLoading(true); setError("");
    try {
      await api.post(`/tasks/${task.id}/bypass`, { reason: bypassReason, comments: bypassComments });
      setSuccess("Bypass request submitted!");
      setShowBypass(false);
      loadTask(task.id);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  const submitTask = async () => {
    setLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/tasks/${task.id}/submit`);
      setSuccess("Task submitted for QR review!");
      setTimeout(() => navigate("/"), 2000);
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setLoading(false); }
  };

  // ── No Task: Show assignment form ──
  if (!taskId) {
    const categoryNames = [...new Set(categoriesData.map(c => c.category))];
    const subcategories = categoriesData.filter(c => c.category === category);

    const handleCatChange = (val) => { setCategory(val); setSubcategory(""); setDescription(""); };
    const handleSubChange = (val) => {
      setSubcategory(val);
      const match = categoriesData.find(c => c.category === category && c.subcategory === val);
      if (match) setDescription(match.description);
    };

    return (
      <DashboardLayout title="Workspace">
        <div className="max-w-lg mx-auto">
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-6 space-y-4">
            <h3 className="text-lg font-semibold text-[#F8FAFC]" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>Get a New Task</h3>
            <p className="text-sm text-[#94A3B8]">Select a category to get assigned a video for review</p>
            {error && <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}
            <form onSubmit={assignTask} className="space-y-4">
              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Category</label>
                <select data-testid="assign-category" value={category} onChange={e => handleCatChange(e.target.value)} required className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2.5 appearance-none">
                  <option value="">Select Category</option>
                  {categoryNames.map(c => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Subcategory</label>
                <select data-testid="assign-subcategory" value={subcategory} onChange={e => handleSubChange(e.target.value)} required disabled={!category} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] focus:outline-none focus:ring-1 focus:ring-[#14B8A6] px-3 py-2.5 appearance-none disabled:opacity-50">
                  <option value="">Select Sub Category</option>
                  {subcategories.map(s => <option key={s.subcategory} value={s.subcategory}>{s.subcategory}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Description</label>
                <textarea data-testid="assign-description" value={description} readOnly rows={3} placeholder="Auto-filled from category selection" className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#94A3B8] placeholder-[#475569] px-3 py-2 resize-none" />
              </div>
              <button data-testid="assign-task-button" type="submit" disabled={loading || !subcategory} className="w-full bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2">
                {loading ? <Spinner size={16} className="animate-spin" /> : <MagnifyingGlass size={16} />}
                {loading ? "Assigning..." : "Get Task"}
              </button>
            </form>
          </div>
        </div>
      </DashboardLayout>
    );
  }

  if (!task) return (
    <DashboardLayout title="Workspace">
      <div className="flex items-center justify-center h-64 text-[#94A3B8]">Loading task...</div>
    </DashboardLayout>
  );

  const step = task.step || "REVIEW";
  const canSubmit = (linterResult?.passed || task.bypass_status === "APPROVED") && topic && prompt;
  const trimmedDuration = trimEnd - trimStart;

  return (
    <DashboardLayout title="Workspace">
      <div className="grid grid-cols-1 lg:grid-cols-[1.5fr_1fr] gap-0 h-[calc(100vh-7rem)] -m-6">
        {/* LEFT: Video Player */}
        <div className="bg-black flex flex-col border-r border-[#1A2222]">
          <div className="flex-1 flex items-center justify-center bg-[#000] relative">
            {task.youtube_url ? (
              <iframe
                data-testid="video-player"
                src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(trimStart)}`}
                className="w-full h-full"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                allowFullScreen
                title="Video Preview"
              />
            ) : (
              <p className="text-[#475569]">No video available</p>
            )}
          </div>

          {/* Video Info Bar */}
          <div className="bg-[#0F0F0F] border-t border-[#1A2222] px-4 py-3 flex items-center gap-6 text-xs">
            <span className="text-[#94A3B8]">Resolution: <span className="text-[#F8FAFC] font-mono">{task.resolution}</span></span>
            <span className="text-[#94A3B8]">FPS: <span className="text-[#F8FAFC] font-mono">{task.fps}</span></span>
            <span className="text-[#94A3B8]">Duration: <span className="text-[#F8FAFC] font-mono">{task.duration}s</span></span>
            <span className="text-[#94A3B8]">Channel: <span className="text-[#F8FAFC]">{task.channel_name}</span></span>
          </div>

          {/* Trim Controls (only when on TRIM step) */}
          {step === "TRIM" && (
            <div className="bg-[#0F0F0F] border-t border-[#1A2222] px-4 py-4 space-y-4">
              <div className="flex items-center gap-2">
                <Scissors size={16} className="text-[#5EEAD4]" />
                <span className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] font-medium">Trim Controls</span>
                <span className={`ml-auto font-mono text-sm font-bold ${trimmedDuration >= 8 && trimmedDuration <= 15 ? "text-[#10B981]" : "text-[#EF4444]"}`}>
                  {trimmedDuration.toFixed(1)}s {trimmedDuration < 8 ? "(min 8s)" : trimmedDuration > 15 ? "(max 15s)" : ""}
                </span>
              </div>

              {/* Range Slider Track */}
              <div className="relative pt-2 pb-1">
                <div className="relative h-8 bg-[#0A0A0A] rounded-sm border border-[#1A2222] overflow-hidden">
                  {/* Selected range highlight */}
                  <div
                    className="absolute top-0 bottom-0 bg-[#0D9488]/30 border-l-2 border-r-2 border-[#14B8A6]"
                    style={{
                      left: `${(trimStart / (task.duration || 1)) * 100}%`,
                      width: `${((trimEnd - trimStart) / (task.duration || 1)) * 100}%`
                    }}
                  />
                  {/* Start handle */}
                  <input
                    data-testid="trim-slider-start"
                    type="range"
                    min={0}
                    max={task.duration || 100}
                    step={0.1}
                    value={trimStart}
                    onChange={e => {
                      const v = parseFloat(e.target.value);
                      if (v < trimEnd) setTrimStart(v);
                    }}
                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
                    style={{ pointerEvents: "auto" }}
                  />
                </div>
                {/* Time markers */}
                <div className="flex justify-between text-[10px] font-mono text-[#475569] mt-1">
                  <span>0s</span>
                  <span>{((task.duration || 0) / 4).toFixed(0)}s</span>
                  <span>{((task.duration || 0) / 2).toFixed(0)}s</span>
                  <span>{((task.duration || 0) * 3 / 4).toFixed(0)}s</span>
                  <span>{(task.duration || 0).toFixed(0)}s</span>
                </div>
              </div>

              {/* Precise Input Boxes */}
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="text-xs text-[#94A3B8] mb-1 block">Start (seconds)</label>
                  <input
                    data-testid="trim-start"
                    type="number"
                    step="0.1"
                    min={0}
                    max={task.duration}
                    value={trimStart}
                    onChange={e => setTrimStart(parseFloat(e.target.value) || 0)}
                    className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm font-mono text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                  />
                </div>
                <div>
                  <label className="text-xs text-[#94A3B8] mb-1 block">End (seconds)</label>
                  <input
                    data-testid="trim-end"
                    type="number"
                    step="0.1"
                    min={0}
                    max={task.duration}
                    value={trimEnd}
                    onChange={e => setTrimEnd(parseFloat(e.target.value) || 0)}
                    className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm font-mono text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                  />
                </div>
                <div>
                  <label className="text-xs text-[#94A3B8] mb-1 block">Duration</label>
                  <div className={`w-full bg-[#0A0A0A] border rounded-sm text-sm font-mono px-3 py-2 ${trimmedDuration >= 8 && trimmedDuration <= 15 ? "border-[#10B981]/50 text-[#10B981]" : "border-[#EF4444]/50 text-[#EF4444]"}`}>
                    {trimmedDuration.toFixed(1)}s
                  </div>
                </div>
              </div>

              {/* Preview trimmed segment */}
              {trimStart > 0 || trimEnd !== task.duration ? (
                <div className="bg-[#0A0A0A] border border-[#1A2222] rounded-sm p-3">
                  <p className="text-xs text-[#94A3B8] mb-2">Trimmed Clip Preview ({trimStart.toFixed(1)}s - {trimEnd.toFixed(1)}s)</p>
                  <div className="aspect-video rounded-sm overflow-hidden">
                    <iframe
                      data-testid="trimmed-preview"
                      src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(trimStart)}&end=${Math.floor(trimEnd)}&autoplay=0`}
                      className="w-full h-full"
                      allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                      allowFullScreen
                      title="Trimmed Preview"
                    />
                  </div>
                </div>
              ) : null}

              <button data-testid="save-trim-button" onClick={saveTrim} disabled={loading || trimmedDuration < 8 || trimmedDuration > 15} className="w-full bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2">
                {loading ? <Spinner size={14} className="animate-spin" /> : <Scissors size={14} />}
                Save Trim & Upload to Drive
              </button>

              {task.download_status === "downloading" && (
                <div className="flex items-center gap-2 text-xs text-[#F59E0B]">
                  <Spinner size={12} className="animate-spin" /> Downloading video in background...
                </div>
              )}
              {task.drive_link && (
                <div className="text-xs text-[#5EEAD4]">
                  Drive: <a href={task.drive_link} target="_blank" rel="noreferrer" className="hover:underline">{task.drive_link}</a>
                </div>
              )}
            </div>
          )}
        </div>

        {/* RIGHT: Workflow Panel */}
        <div className="bg-[#050505] overflow-y-auto p-6 space-y-6">
          {/* Progress Steps */}
          <div className="flex items-center gap-2 text-xs">
            {["REVIEW", "TRIM", "METADATA", "PROMPT_QC", "QR_REVIEW"].map((s, i) => (
              <React.Fragment key={s}>
                <span className={`px-2 py-1 rounded-sm border ${step === s ? "bg-[#0D9488]/10 text-[#5EEAD4] border-[#0D9488]/30" : "text-[#475569] border-[#1A2222]"}`}>
                  {s.replace("_", " ")}
                </span>
                {i < 4 && <ArrowRight size={12} className="text-[#475569]" />}
              </React.Fragment>
            ))}
          </div>

          {/* Messages */}
          {error && <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}
          {success && <div className="p-3 bg-[#10B981]/10 border border-[#10B981]/30 rounded-sm text-[#5EEAD4] text-sm">{success}</div>}

          {/* QR Remarks for SBQ tasks */}
          {task.status === "SBQ_TASK" && task.qr_remarks && (
            <div className="p-4 bg-[#EF4444]/5 border border-[#EF4444]/20 rounded-sm">
              <p className="text-xs uppercase tracking-[0.1em] text-[#FCA5A5] font-medium mb-1">QR Feedback</p>
              <p className="text-sm text-[#F8FAFC]">{task.qr_remarks}</p>
            </div>
          )}

          {/* Step: REVIEW */}
          {step === "REVIEW" && (
            <div className="space-y-4">
              <h3 className="text-lg font-semibold text-[#F8FAFC]" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>Video Relevance Review</h3>
              <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-4 space-y-2 text-sm">
                <p className="text-[#94A3B8]">Title: <span className="text-[#F8FAFC]">{task.title}</span></p>
                <p className="text-[#94A3B8]">Category: <span className="text-[#F8FAFC]">{task.category} / {task.subcategory}</span></p>
                <p className="text-[#94A3B8]">YouTube: <a href={task.youtube_url} target="_blank" rel="noreferrer" className="text-[#5EEAD4] hover:underline">{task.youtube_url}</a></p>
              </div>
              <div className="flex gap-3">
                <button data-testid="approve-video-button" onClick={() => reviewVideo("approve")} disabled={loading} className="flex-1 bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2">
                  <CheckCircle size={16} /> Approve
                </button>
                <button data-testid="reject-video-button" onClick={() => setShowReject(true)} disabled={loading} className="flex-1 bg-[#141414] border border-[#EF4444]/30 text-[#FCA5A5] hover:bg-[#EF4444]/10 rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2">
                  <XCircle size={16} /> Reject
                </button>
              </div>

              {showReject && (
                <div className="bg-[#0F0F0F] border border-[#EF4444]/30 rounded-sm p-4 space-y-3">
                  <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] block">Reject Reason</label>
                  <select data-testid="reject-reason-select" value={rejectReason} onChange={e => setRejectReason(e.target.value)} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]">
                    <option value="">Select reason</option>
                    {REJECT_REASONS.map(r => <option key={r} value={r}>{r}</option>)}
                  </select>
                  <textarea data-testid="reject-comment" value={rejectComment} onChange={e => setRejectComment(e.target.value)} placeholder="Additional comments..." rows={2} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] resize-none" />
                  <div className="flex gap-2">
                    <button onClick={() => reviewVideo("reject")} disabled={!rejectReason || loading} className="bg-[#EF4444] text-white hover:bg-[#DC2626] rounded-sm text-sm px-4 py-2 disabled:opacity-50">Confirm Reject</button>
                    <button onClick={() => setShowReject(false)} className="text-[#94A3B8] hover:text-[#F8FAFC] text-sm px-4 py-2">Cancel</button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Step: METADATA & PROMPT_QC */}
          {(step === "METADATA" || step === "PROMPT_QC") && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-semibold text-[#F8FAFC] mb-4" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>Metadata & Prompt</h3>
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Category</label>
                      <input disabled value={task.category} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#475569] px-3 py-2" />
                    </div>
                    <div>
                      <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Subcategory</label>
                      <input disabled value={task.subcategory} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#475569] px-3 py-2" />
                    </div>
                  </div>
                  <div>
                    <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Topic *</label>
                    <input data-testid="topic-input" value={topic} onChange={e => setTopic(e.target.value)} placeholder="Enter topic" className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]" />
                  </div>
                  <div>
                    <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Style</label>
                    <select data-testid="style-select" value={style} onChange={e => setStyle(e.target.value)} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]">
                      {STYLES.map(s => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">Prompt *</label>
                    <textarea
                      data-testid="prompt-editor"
                      value={prompt}
                      onChange={e => setPrompt(e.target.value)}
                      rows={5}
                      placeholder="Write a detailed prompt describing the video clip..."
                      className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm font-mono text-[#F8FAFC] placeholder-[#475569] p-3 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] resize-none"
                    />
                    <p className="text-xs text-[#475569] mt-1">Word count: {prompt.split(/\s+/).filter(Boolean).length}</p>
                  </div>

                  {step === "METADATA" && (
                    <button data-testid="save-metadata-button" onClick={saveMetadata} disabled={loading || !topic || !prompt} className="bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2 disabled:opacity-50 flex items-center gap-2">
                      {loading ? <Spinner size={14} className="animate-spin" /> : <ArrowRight size={14} />}
                      Save & Run QC
                    </button>
                  )}
                </div>
              </div>

              {/* Linter QC */}
              {step === "PROMPT_QC" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-[#F8FAFC]">Prompt Quality Check</h4>
                    <button data-testid="run-linter-button" onClick={runLinter} disabled={lintLoading || !prompt} className="bg-[#141414] border border-[#263535] text-[#F8FAFC] hover:border-[#14B8A6] rounded-sm text-sm px-3 py-1.5 disabled:opacity-50 flex items-center gap-2">
                      {lintLoading ? <Spinner size={14} className="animate-spin" /> : <CheckCircle size={14} />}
                      Run QC Check
                    </button>
                  </div>

                  {linterResult && (
                    <div className={`border rounded-sm p-4 ${linterResult.passed ? "bg-[#10B981]/10 border-[#10B981]/30" : "bg-[#EF4444]/10 border-[#EF4444]/30"}`}>
                      <div className="flex items-center gap-2 mb-2">
                        {linterResult.passed ? <CheckCircle size={16} className="text-[#10B981]" /> : <Warning size={16} className="text-[#EF4444]" />}
                        <span className={`text-sm font-medium ${linterResult.passed ? "text-[#5EEAD4]" : "text-[#FCA5A5]"}`}>
                          {linterResult.passed ? "All checks passed" : `${linterResult.errors.length} issue(s) found`}
                        </span>
                      </div>
                      {linterResult.errors?.map((err, i) => (
                        <div key={i} className="flex items-start gap-2 mt-2 text-sm">
                          <span className="font-mono text-xs bg-[#EF4444]/20 text-[#FCA5A5] px-1.5 py-0.5 rounded-sm">{err.type}</span>
                          <span className="text-[#F8FAFC]">{err.message}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Bypass Option */}
                  {linterResult && !linterResult.passed && task.bypass_status !== "APPROVED" && (
                    <div>
                      {!showBypass ? (
                        <button data-testid="request-bypass-button" onClick={() => setShowBypass(true)} className="text-[#F59E0B] hover:text-[#FCD34D] text-sm flex items-center gap-2">
                          <Warning size={14} /> Request QC Bypass
                        </button>
                      ) : (
                        <div className="bg-[#0F0F0F] border border-[#F59E0B]/30 rounded-sm p-4 space-y-3">
                          <input data-testid="bypass-reason" value={bypassReason} onChange={e => setBypassReason(e.target.value)} placeholder="Reason for bypass" className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6]" />
                          <textarea data-testid="bypass-comments" value={bypassComments} onChange={e => setBypassComments(e.target.value)} placeholder="Additional comments" rows={2} className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] resize-none" />
                          <div className="flex gap-2">
                            <button onClick={requestBypass} disabled={!bypassReason || loading} className="bg-[#F59E0B] text-black hover:bg-[#FCD34D] rounded-sm text-sm font-medium px-4 py-2 disabled:opacity-50">Submit Bypass</button>
                            <button onClick={() => setShowBypass(false)} className="text-[#94A3B8] hover:text-[#F8FAFC] text-sm px-4 py-2">Cancel</button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {task.bypass_status === "PENDING" && (
                    <div className="p-3 bg-[#F59E0B]/10 border border-[#F59E0B]/30 rounded-sm text-[#FCD34D] text-sm">
                      Bypass request pending review...
                    </div>
                  )}

                  {/* Submit Button */}
                  <button
                    data-testid="submit-task-button"
                    onClick={submitTask}
                    disabled={loading || !canSubmit}
                    className="w-full bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-3 disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    {loading ? <Spinner size={16} className="animate-spin" /> : <PaperPlaneRight size={16} />}
                    Submit for QR Review
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Step: QR_REVIEW or COMPLETE */}
          {(step === "QR_REVIEW" || step === "COMPLETE") && (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <CheckCircle size={48} className="text-[#10B981] mb-4" weight="duotone" />
              <h3 className="text-lg font-semibold text-[#F8FAFC] mb-2" style={{ fontFamily: "'Cabinet Grotesk', sans-serif" }}>
                {step === "QR_REVIEW" ? "Task Submitted" : "Task Completed"}
              </h3>
              <p className="text-sm text-[#94A3B8]">
                {step === "QR_REVIEW" ? "Your task is under QR review." : "This task has been approved!"}
              </p>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
