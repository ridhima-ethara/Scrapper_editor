import React, { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import api from "@/lib/api";
import { formatApiError } from "@/lib/utils";
import {
  CheckCircle, XCircle, VideoCamera, CaretDown, CaretUp,
  Spinner, Warning
} from "@phosphor-icons/react";

export default function QRReviewQueue() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);
  const [remarks, setRemarks] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fetchTasks = () => {
    setLoading(true);
    api.get("/qr/tasks").then(r => setTasks(r.data)).catch(() => {}).finally(() => setLoading(false));
  };

  useEffect(() => { fetchTasks(); }, []);

  const reviewTask = async (taskId, action) => {
    if ((action === "reject_prompt" || action === "reject_video") && !remarks) {
      setError("Remarks are required for rejection");
      return;
    }
    setActionLoading(true); setError(""); setSuccess("");
    try {
      await api.post(`/qr/tasks/${taskId}/review`, { action, remarks });
      setSuccess(`Task ${action.replace("_", " ")} successfully`);
      setExpanded(null);
      setRemarks("");
      fetchTasks();
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    } finally { setActionLoading(false); }
  };

  return (
    <DashboardLayout title="QR Review Queue">
      <div className="space-y-4">
        {error && <div className="p-3 bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-sm text-[#FCA5A5] text-sm">{error}</div>}
        {success && <div className="p-3 bg-[#10B981]/10 border border-[#10B981]/30 rounded-sm text-[#5EEAD4] text-sm">{success}</div>}

        <div className="text-sm text-[#94A3B8]">{tasks.length} task(s) pending review</div>

        {loading ? (
          <div className="flex items-center justify-center h-32 text-[#94A3B8]">Loading...</div>
        ) : tasks.length === 0 ? (
          <div className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm p-12 text-center">
            <CheckCircle size={32} className="text-[#475569] mx-auto mb-3" />
            <p className="text-[#475569]">No tasks pending review</p>
          </div>
        ) : (
          <div className="space-y-3">
            {tasks.map(task => (
              <div key={task.id} data-testid={`qr-task-${task.id}`} className="bg-[#0F0F0F] border border-[#1A2222] rounded-sm overflow-hidden">
                <button
                  onClick={() => { setExpanded(expanded === task.id ? null : task.id); setRemarks(""); setError(""); }}
                  className="w-full flex items-center justify-between p-4 hover:bg-[#141414] transition-colors text-left"
                >
                  <div className="flex items-center gap-4">
                    <div className="w-16 h-10 bg-[#141414] rounded-sm overflow-hidden flex-shrink-0">
                      {task.thumbnail_url ? (
                        <img src={task.thumbnail_url} alt="" className="w-full h-full object-cover" />
                      ) : (
                        <VideoCamera size={20} className="text-[#475569] m-auto mt-2.5" />
                      )}
                    </div>
                    <div>
                      <p className="text-sm text-[#F8FAFC] font-medium">{task.title || task.video_id}</p>
                      <p className="text-xs text-[#94A3B8]">{task.tasker_email} &middot; {task.category}/{task.subcategory}</p>
                    </div>
                  </div>
                  {expanded === task.id ? <CaretUp size={16} className="text-[#94A3B8]" /> : <CaretDown size={16} className="text-[#94A3B8]" />}
                </button>

                {expanded === task.id && (
                  <div className="border-t border-[#1A2222] p-4 space-y-4">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {/* Video Preview */}
                      <div>
                        <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-2">Video Preview</p>
                        <div className="aspect-video bg-black rounded-sm overflow-hidden">
                          <iframe
                            src={`https://www.youtube.com/embed/${task.video_id}?start=${Math.floor(task.trim_start || 0)}`}
                            className="w-full h-full"
                            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                            allowFullScreen
                            title="Review"
                          />
                        </div>
                        <div className="mt-2 flex gap-4 text-xs text-[#94A3B8]">
                          <span>Trim: {task.trim_start}s - {task.trim_end}s</span>
                          <span>Duration: {task.trimmed_duration?.toFixed(1)}s</span>
                          <span>Resolution: {task.resolution}</span>
                        </div>
                      </div>

                      {/* Metadata & Prompt */}
                      <div className="space-y-3">
                        <div>
                          <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1">Topic</p>
                          <p className="text-sm text-[#F8FAFC]">{task.topic || "-"}</p>
                        </div>
                        <div>
                          <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1">Prompt</p>
                          <div className="bg-[#0A0A0A] border border-[#1A2222] rounded-sm p-3 text-sm font-mono text-[#F8FAFC]">
                            {task.prompt || "-"}
                          </div>
                        </div>
                        <div>
                          <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1">Style</p>
                          <span className="bg-[#141414] border border-[#1A2222] rounded-sm px-2 py-0.5 text-xs text-[#F8FAFC]">{task.style}</span>
                        </div>
                        {task.linter_result && (
                          <div className="flex items-center gap-2">
                            {task.linter_result.passed ? (
                              <><CheckCircle size={14} className="text-[#10B981]" /><span className="text-xs text-[#10B981]">Linter Passed</span></>
                            ) : (
                              <><Warning size={14} className="text-[#F59E0B]" /><span className="text-xs text-[#F59E0B]">Linter: {task.linter_result.errors?.length} issue(s) {task.bypass_status === "APPROVED" ? "(bypassed)" : ""}</span></>
                            )}
                          </div>
                        )}
                        {task.drive_link && (
                          <div>
                            <p className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1">Drive Link</p>
                            <a href={task.drive_link} target="_blank" rel="noreferrer" className="text-sm text-[#5EEAD4] hover:underline">{task.drive_link}</a>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Review Actions */}
                    <div className="border-t border-[#1A2222] pt-4 space-y-3">
                      <div>
                        <label className="text-xs uppercase tracking-[0.1em] text-[#94A3B8] mb-1 block">QR Remarks</label>
                        <textarea
                          data-testid={`qr-remarks-${task.id}`}
                          value={remarks}
                          onChange={e => setRemarks(e.target.value)}
                          rows={2}
                          placeholder="Add remarks (required for rejections)"
                          className="w-full bg-[#0A0A0A] border border-[#1A2222] rounded-sm text-sm text-[#F8FAFC] placeholder-[#475569] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#14B8A6] resize-none"
                        />
                      </div>
                      <div className="flex gap-3">
                        <button
                          data-testid={`approve-task-${task.id}`}
                          onClick={() => reviewTask(task.id, "approve")}
                          disabled={actionLoading}
                          className="flex-1 bg-[#0D9488] text-white hover:bg-[#14B8A6] rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2"
                        >
                          {actionLoading ? <Spinner size={14} className="animate-spin" /> : <CheckCircle size={16} />} Approve
                        </button>
                        <button
                          data-testid={`reject-prompt-${task.id}`}
                          onClick={() => reviewTask(task.id, "reject_prompt")}
                          disabled={actionLoading}
                          className="flex-1 bg-[#141414] border border-[#F59E0B]/30 text-[#FCD34D] hover:bg-[#F59E0B]/10 rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2"
                        >
                          <XCircle size={16} /> Reject Prompt
                        </button>
                        <button
                          data-testid={`reject-video-${task.id}`}
                          onClick={() => reviewTask(task.id, "reject_video")}
                          disabled={actionLoading}
                          className="flex-1 bg-[#141414] border border-[#EF4444]/30 text-[#FCA5A5] hover:bg-[#EF4444]/10 rounded-sm transition-colors font-medium text-sm px-4 py-2.5 disabled:opacity-50 flex items-center justify-center gap-2"
                        >
                          <XCircle size={16} /> Reject Video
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
