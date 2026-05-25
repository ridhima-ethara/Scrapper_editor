import React, { useEffect, useState, useCallback, useMemo } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { buildBackendUrl } from "@/lib/backend";
import { formatApiError } from "@/lib/utils";
import { useSearchParams, useNavigate } from "react-router-dom";
import TimelineSlider from "@/components/TimelineSlider";
import {
  Scissors, PaperPlaneRight, CheckCircle, XCircle, Warning,
  ArrowRight, Spinner, MagnifyingGlass, ArrowCounterClockwise,
  Prohibit, SkipForward
} from "@phosphor-icons/react";

const REJECT_REASONS = ["Wrong Category", "Advertisement", "Watermark", "Copyright", "Not English", "Celebrity", "Poor Quality", "Multiple Cuts", "Other"];
const STYLES = ["Exhaustive", "Precise", "Casual", "Narrative", "Creative", "Terse"];
const MAX_WORDS = 180;
const MIN_WORDS = 5;

/**
 * TrimInputs: uses local text state so user can freely type, validates on blur.
 */
function TrimInputs({ trimStart, trimEnd, duration, onStartChange, onEndChange, trimmedDuration }) {
  const [startText, setStartText] = useState(String(trimStart));
  const [endText, setEndText] = useState(String(trimEnd));

  // Sync external → local when slider moves
  useEffect(() => { setStartText(String(trimStart)); }, [trimStart]);
  useEffect(() => { setEndText(String(trimEnd)); }, [trimEnd]);

  const commitStart = () => {
    const v = parseFloat(startText);
    if (!isNaN(v) && v >= 0 && v < trimEnd) { onStartChange(Math.round(v * 10) / 10); }
    else { setStartText(String(trimStart)); }
  };

  const commitEnd = () => {
    const v = parseFloat(endText);
    if (!isNaN(v) && v > trimStart && v <= duration) { onEndChange(Math.round(v * 10) / 10); }
    else { setEndText(String(trimEnd)); }
  };

  const handleKey = (e, commit) => { if (e.key === "Enter") commit(); };

  return (
    <div className="grid grid-cols-3 gap-3">
      <div>
        <label className="text-[10px] text-slate-500 mb-1 block font-semibold">Start (seconds)</label>
        <input data-testid="trim-start" type="text" inputMode="decimal" value={startText}
          onChange={e => setStartText(e.target.value)}
          onBlur={commitStart}
          onKeyDown={e => handleKey(e, commitStart)}
          className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm font-mono text-white px-3 py-2.5 focus:outline-none focus:ring-1 focus:ring-teal-500" />
      </div>
      <div>
        <label className="text-[10px] text-slate-500 mb-1 block font-semibold">End (seconds)</label>
        <input data-testid="trim-end" type="text" inputMode="decimal" value={endText}
          onChange={e => setEndText(e.target.value)}
          onBlur={commitEnd}
          onKeyDown={e => handleKey(e, commitEnd)}
          className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm font-mono text-white px-3 py-2.5 focus:outline-none focus:ring-1 focus:ring-teal-500" />
      </div>
      <div>
        <label className="text-[10px] text-slate-500 mb-1 block font-semibold">Clip Duration</label>
        <div className={`w-full border rounded-lg text-sm font-mono px-3 py-2.5 text-center font-bold ${trimmedDuration >= 8 && trimmedDuration <= 15 ? "border-emerald-500/40 text-emerald-400 bg-emerald-500/5" : "border-red-500/40 text-red-400 bg-red-500/5"}`}>
          {trimmedDuration.toFixed(1)}s
        </div>
      </div>
    </div>
  );
}

export default function TaskerWorkspace() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const taskId = searchParams.get("task");

  const [task, setTask] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [description, setDescription] = useState("");
  const [categoriesData, setCategoriesData] = useState([]);

  const [showReject, setShowReject] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectComment, setRejectComment] = useState("");
  const [showRejectTask, setShowRejectTask] = useState(false);
  const [rejectTaskReason, setRejectTaskReason] = useState("");
  const [rejectTaskComment, setRejectTaskComment] = useState("");

  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(10);
  const [topic, setTopic] = useState("");
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("Precise");
  const [linterResult, setLinterResult] = useState(null);
  const [lintLoading, setLintLoading] = useState(false);
  const [showBypass, setShowBypass] = useState(false);
  const [bypassReason, setBypassReason] = useState("");
  const [bypassComments, setBypassComments] = useState("");

  const wordCount = prompt.trim().split(/\s+/).filter(Boolean).length;
  const overLimit = wordCount > MAX_WORDS;
  const underLimit = wordCount < MIN_WORDS && wordCount > 0;
  const effectiveLinter = linterResult || (task?.linter_result ?? null);
  const qcSnapshot = effectiveLinter?.prompt_snapshot ?? null;
  const qcStale = !!effectiveLinter && qcSnapshot !== null && qcSnapshot !== prompt;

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
    } catch { setError("Failed to load task"); }
  }, []);

  useEffect(() => {
    if (taskId) {
      // Reset stale state when switching to a new task so the video player
      // and form fields reload cleanly instead of carrying over previous task data.
      setTask(null);
      setError("");
      setSuccess("");
      setLinterResult(null);
      setPrompt("");
      setTopic("");
      setStyle("Precise");
      loadTask(taskId);
    }
    else api.get("/videos/categories").then(r => setCategoriesData(r.data)).catch(() => {});
  }, [taskId, loadTask]);

  // Stable video URL: only changes when the task id or its trimmed file changes.
  // Using Date.now() in the src caused the <video> to fully reload (and autoplay
  // from the start) on every parent re-render — e.g. while typing in the prompt.
  const videoSrc = useMemo(() => {
    if (!task?.id) return null;
    const cacheKey = encodeURIComponent(task.trimmed_path || task.updated_at || task.id);
    return buildBackendUrl(`/api/tasks/${task.id}/video?v=${cacheKey}`);
  }, [task?.id, task?.trimmed_path, task?.updated_at]);

  useEffect(() => {
    if (!task || !task.id) return;
    if (task.download_status === "completed" || task.download_status === "failed") return;
    if (!task.download_status && task.step !== "TRIM" && task.step !== "METADATA" && task.step !== "PROMPT_QC") return;
    let active = true;
    const interval = setInterval(async () => {
      try {
        const { data } = await api.get(`/tasks/${task.id}/drive-status`);
        if (!active) return;
        if (data.download_status === "completed" || data.download_status === "failed") {
          clearInterval(interval);
          loadTask(task.id);
        }
      } catch (err) {
        if (process.env.NODE_ENV === "development") console.warn("drive-status poll failed:", err.message);
      }
    }, 3000);
    return () => { active = false; clearInterval(interval); };
  }, [task?.id, task?.download_status, task?.step, loadTask]);

  const retryDownload = async () => {
    setLoading(true); setError("");
    try {
      await api.post(`/tasks/${task.id}/review`, { action: "approve" });
      setSuccess("Retrying download...");
      loadTask(task.id);
    } catch (err) { setError("Retry failed. The video may be unavailable."); }
    finally { setLoading(false); }
  };

  const assignTask = async (e) => {
    e.preventDefault();
    setLoading(true); setError("");
    try {
      const { data } = await api.post("/tasks/assign", { category, subcategory, description });
      navigate(`/workspace?task=${data.id}`);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const reviewVideo = async (action) => {
    setLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/tasks/${task.id}/review`, { action, reject_reason: rejectReason, reject_comment: rejectComment });
      if (action === "approve") { setSuccess("Video approved! Set your trim points."); loadTask(task.id); }
      else { setSuccess("Video rejected."); setTimeout(() => navigate("/"), 1500); }
      setShowReject(false);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const saveTrim = async () => {
    setLoading(true); setError("");
    try {
      await api.post(`/tasks/${task.id}/trim`, { trim_start: trimStart, trim_end: trimEnd });
      // The clip is cached locally — Drive upload only happens on final submit.
      setSuccess("Trim saved. Preparing the cached clip...");
      loadTask(task.id);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const retrim = async () => {
    setLoading(true); setError("");
    try {
      await api.post(`/tasks/${task.id}/retrim`);
      setSuccess("Sent back to trim. Adjust your clip.");
      loadTask(task.id);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const rejectTask = async () => {
    setLoading(true); setError("");
    const currentTask = task;
    try {
      await api.post(`/tasks/${currentTask.id}/reject-task`, { reason: rejectTaskReason, comment: rejectTaskComment });
      setSuccess("Task rejected.");
      setShowRejectTask(false);
      setTimeout(() => autoNextTask(currentTask), 1500);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const saveMetadata = async () => {
    setLoading(true); setError("");
    try {
      await api.post(`/tasks/${task.id}/metadata`, { topic, prompt, style, resolution: task.resolution || "1920x1080", fps: String(task.fps || "30") });
      setSuccess("Metadata saved! Running QC check...");
      await loadTask(task.id);
      setLintLoading(true);
      try {
        const { data } = await api.post(`/tasks/${task.id}/lint`, { prompt });
        setLinterResult(data);
        if (data.passed) {
          setSuccess("Metadata saved & QC passed! You can now submit.");
        } else {
          setSuccess("");
          setError(`QC found ${data.errors.length} issue(s). Fix them or request a bypass.`);
        }
      } catch (lintErr) {
        setError(formatApiError(lintErr.response?.data?.detail));
      } finally {
        setLintLoading(false);
      }
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const runLinter = async () => {
    setLintLoading(true); setError("");
    try {
      const { data } = await api.post(`/tasks/${task.id}/lint`, { prompt });
      setLinterResult(data);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLintLoading(false); }
  };

  const requestBypass = async () => {
    setLoading(true);
    try {
      await api.post(`/tasks/${task.id}/bypass`, { reason: bypassReason, comments: bypassComments });
      setSuccess("Bypass request submitted!");
      setShowBypass(false);
      loadTask(task.id);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const submitTask = async () => {
    if (overLimit || underLimit) { setError(`Prompt must be between ${MIN_WORDS} and ${MAX_WORDS} words (currently ${wordCount})`); return; }
    if (task.download_status !== "completed") { setError("Trimmed video not ready. Please trim the video first."); return; }

    setLoading(true); setError("");
    try {
      const { data: rel } = await api.post(`/tasks/${task.id}/validate-relevance`);
      if (!rel.passed) {
        const msgs = rel.issues.map(i => i.message).join(" ");
        setError(`Relevance issues: ${msgs}`);
        setLoading(false);
        return;
      }
      setSuccess("Submitting...");
      const { data } = await api.post(`/tasks/${task.id}/submit`);
      setSuccess(data.message || "Submitted!");
      const currentTask = task;
      setTimeout(() => autoNextTask(currentTask), 2000);
    } catch (err) { setError(formatApiError(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  const autoNextTask = async (currentTask) => {
    const t = currentTask || task;
    if (!t) return;
    try {
      const { data } = await api.post("/tasks/auto-next", { category: t.category, subcategory: t.subcategory, description: t.description || "" });
      if (data.task) {
        navigate(`/workspace?task=${data.task.id}`);
        setSuccess(""); setError("");
      } else {
        setSuccess("No more tasks available in this category. Select a new category to continue.");
        setTimeout(() => navigate("/workspace"), 2500);
      }
    } catch (err) {
      setError("Couldn't load the next task automatically. Click 'Next Task' to retry.");
    }
  };

  // ── No Task: Assignment form ──
  if (!taskId) {
    const categoryNames = [...new Set(categoriesData.map(c => c.category))];
    const subcategories = categoriesData.filter(c => c.category === category);
    const handleCatChange = (v) => { setCategory(v); setSubcategory(""); setDescription(""); };
    const handleSubChange = (v) => { setSubcategory(v); const m = categoriesData.find(c => c.category === category && c.subcategory === v); if (m) setDescription(m.description); };

    return (
      <DashboardLayout title="Workspace">
        <div className="max-w-lg mx-auto animate-in">
          <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-6 space-y-4">
            <h3 className="text-lg font-bold text-white">Get a New Task</h3>
            <p className="text-sm text-slate-400">Select a category to start reviewing videos</p>
            {error && <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-300 text-sm">{error}</div>}
            <form onSubmit={assignTask} className="space-y-4">
              <div>
                <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1.5 block">Category</label>
                <select data-testid="assign-category" value={category} onChange={e => handleCatChange(e.target.value)} required
                  className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white focus:outline-none focus:ring-1 focus:ring-teal-500 px-3 py-2.5">
                  <option value="">Select Category</option>
                  {categoryNames.map(c => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                </select>
              </div>
              <div>
                <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1.5 block">Sub Category</label>
                <select data-testid="assign-subcategory" value={subcategory} onChange={e => handleSubChange(e.target.value)} required disabled={!category}
                  className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white focus:outline-none focus:ring-1 focus:ring-teal-500 px-3 py-2.5 disabled:opacity-40">
                  <option value="">Select Sub Category</option>
                  {subcategories.map(s => <option key={s.subcategory} value={s.subcategory}>{s.subcategory}</option>)}
                </select>
              </div>
              {description && <p className="text-xs text-slate-500 bg-white/[0.02] rounded-lg p-3">{description}</p>}
              <button data-testid="assign-task-button" type="submit" disabled={loading || !subcategory}
                className="w-full bg-teal-600 text-white hover:bg-teal-500 rounded-lg font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all shadow-lg shadow-teal-500/10">
                {loading ? <Spinner size={16} className="animate-spin" /> : <MagnifyingGlass size={16} />}
                {loading ? "Finding task..." : "Get Task"}
              </button>
            </form>
          </div>
        </div>
      </DashboardLayout>
    );
  }

  if (!task) return <DashboardLayout title="Workspace"><div className="flex items-center justify-center h-64 text-slate-400"><Spinner size={20} className="animate-spin mr-2" /> Loading task...</div></DashboardLayout>;

  const step = task.step || "REVIEW";
  const canSubmit = (effectiveLinter?.passed || task.bypass_status === "APPROVED") && topic && prompt && !overLimit && !underLimit && task.download_status === "completed" && !qcStale;
  const trimmedDuration = trimEnd - trimStart;

  return (
    <DashboardLayout title="Workspace" noPad>
      <div className="grid grid-cols-1 lg:grid-cols-[1.5fr_1fr] h-[calc(100vh-3.5rem)]">
        {/* LEFT: Video */}
        <div className="bg-black flex flex-col border-r border-[#151919]">
          <div className="flex-1 flex items-center justify-center relative">
            {/* After trim: ONLY show cached trimmed video (never YouTube) */}
            {(step === "METADATA" || step === "PROMPT_QC" || step === "QR_REVIEW" || step === "COMPLETE") ? (
              task.download_status === "completed" && task.trimmed_path ? (
                <video data-testid="video-player" controls preload="metadata" className="w-full h-full object-contain bg-black"
                  key={`local-${task.id}-${task.trimmed_path}`}
                  src={videoSrc} />
              ) : task.download_status === "downloading" ? (
                <div className="flex flex-col items-center gap-3 p-8">
                  <Spinner size={36} className="animate-spin text-teal-400" />
                  <p className="text-sm text-slate-300">Downloading trimmed clip...</p>
                  <p className="text-xs text-slate-500">This may take 1-2 minutes</p>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-4 p-8 max-w-sm text-center">
                  <Warning size={36} className="text-red-400" />
                  <p className="text-sm text-white font-medium">Trimmed clip not available</p>
                  <p className="text-xs text-slate-400">
                    {task.download_error || "Download failed or hasn't started. Go back to Trim step to re-download."}
                  </p>
                  <button onClick={retrim} disabled={loading}
                    className="bg-teal-600 text-white rounded-lg text-xs font-semibold px-4 py-2 hover:bg-teal-500 transition-all flex items-center gap-1.5">
                    <ArrowCounterClockwise size={12} /> Retrim & Redownload
                  </button>
                </div>
              )
            ) : (
              /* REVIEW/TRIM: Show YouTube embed */
              task.download_status === "completed" && task.trimmed_path ? (
                <video data-testid="video-player" controls preload="metadata" className="w-full h-full object-contain bg-black"
                  key={`local-${task.id}`}
                  src={videoSrc} />
              ) : task.download_status === "downloading" ? (
                <div className="flex flex-col items-center gap-3">
                  <Spinner size={32} className="animate-spin text-teal-400" />
                  <p className="text-sm text-slate-400">Downloading trimmed clip...</p>
                </div>
              ) : task.youtube_url ? (
                <iframe data-testid="video-player"
                  src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(step === "TRIM" ? trimStart : 0)}`}
                  className="w-full h-full" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowFullScreen title="Video" />
              ) : <p className="text-slate-600">No video</p>
            )}
          </div>

          {/* Info bar */}
          <div className="bg-[#0A0A0A] border-t border-[#151919] px-4 py-2.5 flex items-center gap-5 text-[11px] flex-wrap">
            <span className="text-slate-500">Res: <span className="text-white font-mono">{task.resolution}</span></span>
            <span className="text-slate-500">FPS: <span className="text-white font-mono">{task.fps}</span></span>
            <span className="text-slate-500">Duration: <span className="text-white font-mono">{task.trimmed_duration ? `${task.trimmed_duration.toFixed(1)}s (trimmed)` : `${task.duration}s`}</span></span>
            <span className="text-slate-500">
              Audio:{" "}
              <span data-testid="audio-sample-rate" className={`font-mono font-semibold ${task.audio_sample_rate === 48000 ? "text-emerald-400" : task.audio_sample_rate ? "text-red-400" : "text-slate-400"}`}>
                {task.audio_sample_rate ? `${(task.audio_sample_rate / 1000).toFixed(1)} kHz` : "—"}
              </span>
            </span>
            <span className="text-slate-500">Channel: <span className="text-white">{task.channel_name}</span></span>
            {task.download_status === "completed" && <span className="text-emerald-400 font-semibold ml-auto">Playing trimmed clip from cache</span>}
            {task.download_status === "downloading" && <span className="text-amber-400 font-semibold ml-auto">Downloading...</span>}
            {task.drive_link && <a href={task.drive_link} target="_blank" rel="noreferrer" className="text-teal-400 hover:underline">Drive</a>}
          </div>

          {/* TRIM controls */}
          {step === "TRIM" && (
            <div className="bg-[#0A0A0A] border-t border-[#151919] px-4 py-4 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Scissors size={14} className="text-teal-400" />
                  <span className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Trim Controls</span>
                </div>
                <span className={`font-mono text-sm font-bold ${trimmedDuration >= 8 && trimmedDuration <= 15 ? "text-emerald-400" : "text-red-400"}`}>
                  {trimmedDuration.toFixed(1)}s {trimmedDuration < 8 ? "(min 8s)" : trimmedDuration > 15 ? "(max 15s)" : ""}
                </span>
              </div>

              {/* Timeline Slider — synced bidirectionally with inputs */}
              <TimelineSlider
                duration={task.duration || 60}
                start={trimStart}
                end={trimEnd}
                onStartChange={setTrimStart}
                onEndChange={setTrimEnd}
              />

              {/* Precise Inputs — synced with slider */}
              <TrimInputs
                trimStart={trimStart} trimEnd={trimEnd} duration={task.duration || 60}
                onStartChange={setTrimStart} onEndChange={setTrimEnd}
                trimmedDuration={trimmedDuration}
              />

              {/* Preview */}
              <div className="bg-[#080808] border border-[#1A2222] rounded-xl p-3">
                <p className="text-[10px] text-slate-500 mb-2 font-semibold">Trimmed Preview ({trimStart.toFixed(1)}s → {trimEnd.toFixed(1)}s)</p>
                <div className="aspect-video rounded-lg overflow-hidden">
                  <iframe data-testid="trimmed-preview" key={`${Math.floor(trimStart)}-${Math.floor(trimEnd)}`}
                    src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(trimStart)}&end=${Math.floor(trimEnd)}`}
                    className="w-full h-full" allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowFullScreen title="Preview" />
                </div>
              </div>

              <button data-testid="save-trim-button" onClick={saveTrim} disabled={loading || trimmedDuration < 8 || trimmedDuration > 15}
                className="w-full bg-teal-600 text-white hover:bg-teal-500 rounded-xl font-bold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all shadow-lg shadow-teal-500/10">
                {loading ? <Spinner size={14} className="animate-spin" /> : <Scissors size={14} />}
                Save Trim & Download Clip
              </button>

              {/* Status indicators */}
              {task.download_status === "downloading" && (
                <div className="flex items-center gap-2 bg-amber-500/5 border border-amber-500/15 rounded-xl px-4 py-3">
                  <Spinner size={14} className="animate-spin text-amber-400" />
                  <span className="text-xs text-amber-300">Downloading trimmed clip... (1-2 min)</span>
                </div>
              )}
              {task.download_status === "failed" && (
                <div className="bg-red-500/5 border border-red-500/15 rounded-xl px-4 py-3">
                  <p className="text-xs text-red-300">Download failed. Try adjusting trim points and save again.</p>
                </div>
              )}
              {task.download_status === "completed" && (
                <div className="bg-emerald-500/5 border border-emerald-500/15 rounded-xl px-4 py-3 flex items-center gap-2">
                  <CheckCircle size={14} className="text-emerald-400" weight="fill" />
                  <span className="text-xs text-emerald-300">Trimmed clip ready. Will upload to Drive on submit.</span>
                </div>
              )}
            </div>
          )}
        </div>

        {/* RIGHT: Workflow Panel */}
        <div className="bg-[#050505] overflow-y-auto p-5 space-y-5">
          {/* Steps */}
          <div className="flex items-center gap-1.5 text-[10px] flex-wrap">
            {["REVIEW", "TRIM", "METADATA", "PROMPT_QC", "QR_REVIEW"].map((s, i) => (
              <React.Fragment key={s}>
                <span className={`px-2 py-1 rounded-md border font-semibold ${step === s ? "bg-teal-500/10 text-teal-300 border-teal-500/30" : "text-slate-600 border-[#161A1A]"}`}>
                  {s.replace(/_/g, " ")}
                </span>
                {i < 4 && <ArrowRight size={10} className="text-slate-700" />}
              </React.Fragment>
            ))}
          </div>

          {/* Messages */}
          {error && <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-300 text-sm animate-in">{error}</div>}
          {success && <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-lg text-emerald-300 text-sm animate-in">{success}</div>}

          {/* Reject Task (always visible) */}
          {step !== "QR_REVIEW" && step !== "COMPLETE" && step !== "REJECTED" && (
            <button data-testid="reject-task-btn" onClick={() => setShowRejectTask(true)}
              className="text-xs text-red-400 hover:text-red-300 flex items-center gap-1.5 transition-colors">
              <Prohibit size={12} /> Reject / Skip This Task
            </button>
          )}

          {showRejectTask && (
            <div className="bg-[#0C0C0C] border border-red-500/20 rounded-xl p-4 space-y-3 animate-in">
              <select value={rejectTaskReason} onChange={e => setRejectTaskReason(e.target.value)}
                className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2">
                <option value="">Select reason...</option>
                {REJECT_REASONS.map(r => <option key={r} value={r}>{r}</option>)}
              </select>
              <textarea value={rejectTaskComment} onChange={e => setRejectTaskComment(e.target.value)} placeholder="Comment..." rows={2}
                className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 resize-none" />
              <div className="flex gap-2">
                <button onClick={rejectTask} disabled={!rejectTaskReason || loading}
                  className="bg-red-500 text-white rounded-lg text-sm px-4 py-2 disabled:opacity-40 font-medium">Confirm Reject</button>
                <button onClick={() => setShowRejectTask(false)} className="text-slate-400 text-sm px-4 py-2">Cancel</button>
              </div>
            </div>
          )}

          {/* QR Remarks */}
          {task.status === "SBQ_TASK" && task.qr_remarks && (
            <div className="p-4 bg-red-500/5 border border-red-500/15 rounded-xl animate-in">
              <p className="text-[10px] uppercase tracking-widest text-red-400 font-semibold mb-1">QR Feedback</p>
              <p className="text-sm text-white">{task.qr_remarks}</p>
            </div>
          )}

          {/* REVIEW Step */}
          {step === "REVIEW" && (
            <div className="space-y-4 animate-in">
              <h3 className="text-lg font-bold text-white">Video Relevance Review</h3>
              <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-4 space-y-2 text-sm">
                <p className="text-slate-400">Title: <span className="text-white">{task.title}</span></p>
                <p className="text-slate-400">Category: <span className="text-white">{task.category} / {task.subcategory}</span></p>
                <p className="text-slate-400">YouTube: <a href={task.youtube_url} target="_blank" rel="noreferrer" className="text-teal-400 hover:underline">{task.youtube_url}</a></p>
              </div>
              <div className="flex gap-3">
                <button data-testid="approve-video-button" onClick={() => reviewVideo("approve")} disabled={loading}
                  className="flex-1 bg-teal-600 text-white hover:bg-teal-500 rounded-xl font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all">
                  <CheckCircle size={16} /> Approve
                </button>
                <button data-testid="reject-video-button" onClick={() => setShowReject(true)} disabled={loading}
                  className="flex-1 bg-red-500/10 border border-red-500/20 text-red-300 hover:bg-red-500/20 rounded-xl font-semibold text-sm px-4 py-3 disabled:opacity-40 flex items-center justify-center gap-2 transition-all">
                  <XCircle size={16} /> Reject
                </button>
              </div>
              {showReject && (
                <div className="bg-[#0C0C0C] border border-red-500/20 rounded-xl p-4 space-y-3 animate-in">
                  <select data-testid="reject-reason-select" value={rejectReason} onChange={e => setRejectReason(e.target.value)}
                    className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2">
                    <option value="">Select reason</option>
                    {REJECT_REASONS.map(r => <option key={r} value={r}>{r}</option>)}
                  </select>
                  <textarea data-testid="reject-comment" value={rejectComment} onChange={e => setRejectComment(e.target.value)} placeholder="Comments..." rows={2}
                    className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 resize-none" />
                  <div className="flex gap-2">
                    <button onClick={() => reviewVideo("reject")} disabled={!rejectReason || loading}
                      className="bg-red-500 text-white rounded-lg text-sm px-4 py-2 disabled:opacity-40 font-medium">Confirm Reject</button>
                    <button onClick={() => setShowReject(false)} className="text-slate-400 text-sm px-4 py-2">Cancel</button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* METADATA & PROMPT_QC */}
          {(step === "METADATA" || step === "PROMPT_QC") && (
            <div className="space-y-5 animate-in">
              {/* Retrim option */}
              <button data-testid="retrim-button" onClick={retrim} disabled={loading}
                className="text-xs text-amber-400 hover:text-amber-300 flex items-center gap-1.5 transition-colors">
                <ArrowCounterClockwise size={12} /> Retrim Video
              </button>

              {/* Auto-filled metadata */}
              <div className="bg-[#0C0C0C] border border-[#161A1A] rounded-xl p-4">
                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Video Metadata (Auto-filled)</p>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div><span className="text-slate-500 text-xs">video_file:</span><p className="text-white font-mono text-xs">{task.video_id}</p></div>
                  <div><span className="text-slate-500 text-xs">duration_seconds:</span><p className="text-white font-mono text-xs">{task.trimmed_duration?.toFixed(1) || task.duration}s</p></div>
                  <div><span className="text-slate-500 text-xs">resolution:</span><p className="text-white font-mono text-xs">{task.resolution}</p></div>
                  <div><span className="text-slate-500 text-xs">fps:</span><p className="text-white font-mono text-xs">{task.fps}</p></div>
                </div>
              </div>

              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div><label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Category</label>
                    <input disabled value={task.category} className="w-full bg-[#080808] border border-[#161A1A] rounded-lg text-sm text-slate-500 px-3 py-2" /></div>
                  <div><label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Subcategory</label>
                    <input disabled value={task.subcategory} className="w-full bg-[#080808] border border-[#161A1A] rounded-lg text-sm text-slate-500 px-3 py-2" /></div>
                </div>
                <div><label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Topic *</label>
                  <input data-testid="topic-input" value={topic} onChange={e => setTopic(e.target.value)} placeholder="Enter topic"
                    className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 focus:outline-none focus:ring-1 focus:ring-teal-500" /></div>
                <div><label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-1 block">Style</label>
                  <select data-testid="style-select" value={style} onChange={e => setStyle(e.target.value)}
                    className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 focus:outline-none focus:ring-1 focus:ring-teal-500">
                    {STYLES.map(s => <option key={s} value={s}>{s}</option>)}
                  </select></div>
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Prompt *</label>
                    <span className={`text-xs font-mono font-bold ${overLimit ? "text-red-400" : underLimit ? "text-amber-400" : wordCount > 160 ? "text-amber-400" : "text-slate-500"}`}>
                      {wordCount}/{MAX_WORDS} words {underLimit ? `(min ${MIN_WORDS})` : ""}
                    </span>
                  </div>
                  <textarea data-testid="prompt-editor" value={prompt} onChange={e => setPrompt(e.target.value)} rows={5}
                    placeholder="Write a detailed prompt describing the video clip..."
                    className={`w-full bg-[#080808] border rounded-lg text-sm font-mono text-white p-3 focus:outline-none focus:ring-1 resize-none ${overLimit ? "border-red-500/50 focus:ring-red-500" : qcStale ? "border-amber-500/50 focus:ring-amber-500" : "border-[#1A2222] focus:ring-teal-500"}`} />
                  {overLimit && <p className="text-xs text-red-400 mt-1">Exceeds {MAX_WORDS} word limit.</p>}
                  {qcStale && !overLimit && (
                    <p data-testid="qc-stale-warning" className="text-xs text-amber-400 mt-1 flex items-center gap-1">
                      <Warning size={10} weight="fill" /> Prompt edited — re-run QC before submitting.
                    </p>
                  )}
                  {underLimit && <p className="text-xs text-amber-400 mt-1">Minimum {MIN_WORDS} words required.</p>}
                </div>

                {step === "METADATA" && (
                  <button data-testid="save-metadata-button" onClick={saveMetadata} disabled={loading || !topic || !prompt || overLimit}
                    className="bg-teal-600 text-white hover:bg-teal-500 rounded-lg font-semibold text-sm px-4 py-2.5 disabled:opacity-40 flex items-center gap-2 transition-all">
                    {loading ? <Spinner size={14} className="animate-spin" /> : <ArrowRight size={14} />}
                    Save & Run QC
                  </button>
                )}
              </div>

              {/* Linter QC */}
              {step === "PROMPT_QC" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-bold text-white">Prompt Quality Check</h4>
                    <button data-testid="run-linter-button" onClick={runLinter} disabled={lintLoading || !prompt || overLimit}
                      className="bg-white/[0.06] border border-[#1A2222] text-white hover:border-teal-500/30 rounded-lg text-xs px-3 py-1.5 disabled:opacity-40 flex items-center gap-2">
                      {lintLoading ? <Spinner size={12} className="animate-spin" /> : <CheckCircle size={12} />} Run QC
                    </button>
                  </div>
                  {effectiveLinter && (
                    <div className={`border rounded-xl p-4 ${effectiveLinter.passed ? "bg-emerald-500/5 border-emerald-500/20" : "bg-red-500/5 border-red-500/20"}`}>
                      <div className="flex items-center gap-2 mb-2">
                        {effectiveLinter.passed ? <CheckCircle size={14} className="text-emerald-400" /> : <Warning size={14} className="text-red-400" />}
                        <span className={`text-sm font-semibold ${effectiveLinter.passed ? "text-emerald-300" : "text-red-300"}`}>
                          {effectiveLinter.passed ? "All checks passed" : `${effectiveLinter.errors?.length ?? 0} issue(s)`}
                        </span>
                      </div>
                      {effectiveLinter.errors?.map((err, i) => (
                        <div key={i} className="flex items-start gap-2 mt-2 text-sm">
                          <span className="font-mono text-[10px] bg-red-500/15 text-red-300 px-1.5 py-0.5 rounded">{err.type}</span>
                          <span className="text-white">{err.message}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {effectiveLinter && !effectiveLinter.passed && task.bypass_status !== "APPROVED" && !showBypass && (
                    <button data-testid="request-bypass-button" onClick={() => setShowBypass(true)}
                      className="text-amber-400 hover:text-amber-300 text-xs flex items-center gap-1.5"><Warning size={12} /> Request QC Bypass</button>
                  )}
                  {showBypass && (
                    <div className="bg-[#0C0C0C] border border-amber-500/20 rounded-xl p-4 space-y-3 animate-in">
                      <input data-testid="bypass-reason" value={bypassReason} onChange={e => setBypassReason(e.target.value)} placeholder="Reason for bypass"
                        className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2" />
                      <textarea data-testid="bypass-comments" value={bypassComments} onChange={e => setBypassComments(e.target.value)} placeholder="Comments" rows={2}
                        className="w-full bg-[#080808] border border-[#1A2222] rounded-lg text-sm text-white px-3 py-2 resize-none" />
                      <div className="flex gap-2">
                        <button onClick={requestBypass} disabled={!bypassReason || loading}
                          className="bg-amber-500 text-black rounded-lg text-sm font-semibold px-4 py-2 disabled:opacity-40">Submit Bypass</button>
                        <button onClick={() => setShowBypass(false)} className="text-slate-400 text-sm px-4">Cancel</button>
                      </div>
                    </div>
                  )}
                  {task.bypass_status === "PENDING" && (
                    <div className="p-3 bg-amber-500/10 border border-amber-500/20 rounded-lg text-amber-300 text-sm">Bypass request pending...</div>
                  )}
                  <button data-testid="submit-task-button" onClick={submitTask} disabled={loading || !canSubmit}
                    className="w-full bg-teal-600 text-white hover:bg-teal-500 rounded-xl font-bold text-sm px-4 py-3.5 disabled:opacity-40 flex items-center justify-center gap-2 transition-all shadow-lg shadow-teal-500/10">
                    {loading ? <Spinner size={16} className="animate-spin" /> : <PaperPlaneRight size={16} />}
                    Submit for QR Review
                  </button>
                </div>
              )}
            </div>
          )}

          {/* COMPLETE / QR_REVIEW */}
          {(step === "QR_REVIEW" || step === "COMPLETE") && (
            <div className="flex flex-col items-center justify-center py-12 text-center animate-in">
              <CheckCircle size={48} className="text-emerald-400 mb-4" weight="fill" />
              <h3 className="text-lg font-bold text-white mb-2">{step === "QR_REVIEW" ? "Task Submitted" : "Task Completed"}</h3>
              <p className="text-sm text-slate-400 mb-4">{step === "QR_REVIEW" ? "Under QR review" : "Approved!"}</p>
              <button onClick={() => autoNextTask(task)} className="bg-teal-600 text-white rounded-lg font-semibold text-sm px-6 py-2.5 flex items-center gap-2 hover:bg-teal-500 transition-all">
                <SkipForward size={14} /> Next Task
              </button>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
